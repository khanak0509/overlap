import asyncio
from collections import defaultdict

from sqlmodel import delete, select

from app.config import get_settings
from app.db import kv_set, session
from app.models import Company, EmailCandidate, Person, now
from app.services import email_finder as F
from app.services import email_verify as V

MAX_CANDIDATES = 6


async def run(person_ids: list[int] | None = None, probe: bool | None = None) -> dict:
    probe = get_settings().smtp_probe_enabled if probe is None else probe
    with session() as s:
        query = select(Person)
        if person_ids:
            query = query.where(Person.id.in_(person_ids))
        people = list(s.exec(query))
        companies = {c.id: c for c in s.exec(select(Company))}
        all_people = list(s.exec(select(Person)))
    by_domain: dict[str, list[Person]] = defaultdict(list)
    for p in people:
        domain = companies[p.company_id].domain
        if domain:
            by_domain[domain].append(p)
    published: dict[str, list[tuple[str, F.NameParts]]] = defaultdict(list)
    for p in all_people:
        if p.public_email and "@" in p.public_email:
            published[p.public_email.split("@")[1].lower()].append((p.public_email, F.split_name(p.name)))

    reports = dict(zip(by_domain, await asyncio.gather(*(V.lookup_mx(d) for d in by_domain)), strict=True))
    if probe:
        for report in reports.values():
            report.catch_all = await V.detect_catch_all(report)

    rows: list[EmailCandidate] = []
    for domain, members in by_domain.items():
        report = reports[domain]
        priors = F.learned_priors(published.get(domain, []))
        learned = {F.detect_pattern(a, n) for a, n in published.get(domain, [])} - {None}
        for p in members:
            person_rows: list[EmailCandidate] = []
            if p.public_email:
                v = V.verdict(p.public_email.lower(), report, 1.0, "not_probed", "published")
                person_rows.append(
                    EmailCandidate(
                        person_id=p.id,
                        address=p.public_email.lower(),
                        pattern="published",
                        prior=1.0,
                        evidence="published",
                        mx_ok=bool(report.mx),
                        provider=report.provider,
                        status=v.status,
                        confidence=v.confidence,
                        reason=v.reason,
                    )
                )
            for cand in F.candidates(p.name, domain, priors)[:MAX_CANDIDATES]:
                if p.public_email and cand.address == p.public_email.lower():
                    continue
                smtp_result = (
                    await V.smtp_probe(report, cand.address) if probe and report.mx else "not_probed"
                )
                evidence = "domain_pattern" if cand.pattern in learned else "pattern_prior"
                v = V.verdict(cand.address, report, cand.prior, smtp_result, evidence)
                person_rows.append(
                    EmailCandidate(
                        person_id=p.id,
                        address=cand.address,
                        pattern=cand.pattern,
                        prior=cand.prior,
                        evidence=evidence,
                        mx_ok=bool(report.mx),
                        provider=report.provider,
                        smtp_result=smtp_result,
                        catch_all=report.catch_all,
                        status=v.status,
                        confidence=v.confidence,
                        reason=v.reason,
                        checked_at=now(),
                    )
                )
            if person_rows:
                max(person_rows, key=lambda r: r.confidence).is_best = True
            rows += person_rows

    with session() as s:
        ids = [p.id for p in people]
        s.exec(delete(EmailCandidate).where(EmailCandidate.person_id.in_(ids)))
        s.add_all(rows)
        s.commit()
        summary = summarize(s, probe)
        kv_set(s, "email_run", summary)
    return summary


def summarize(s, probe: bool) -> dict:
    best = list(s.exec(select(EmailCandidate).where(EmailCandidate.is_best.is_(True))))  # noqa: E712
    statuses: dict[str, int] = defaultdict(int)
    for row in best:
        statuses[row.status] += 1
    domains: dict[str, EmailCandidate] = {}
    for row in best:
        domains.setdefault(row.address.rsplit("@", 1)[-1].lower(), row)
    providers: dict[str, int] = defaultdict(int)
    for row in domains.values():
        providers[row.provider or "none"] += 1
    known_catch_all = [r.catch_all for r in domains.values() if r.catch_all is not None]
    return {
        "ran_at": now().isoformat(),
        "people": len(best),
        "domains": len(domains),
        "domains_with_mx": sum(1 for r in domains.values() if r.mx_ok),
        "providers": dict(sorted(providers.items(), key=lambda kv: -kv[1])),
        "statuses": dict(statuses),
        "probe_enabled": probe,
        "catch_all_rate": (sum(known_catch_all) / len(known_catch_all)) if known_catch_all else None,
        "avg_confidence": round(sum(r.confidence for r in best) / len(best), 3) if best else 0,
    }
