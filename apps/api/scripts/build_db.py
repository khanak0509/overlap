import argparse
import asyncio
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

import httpx
import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlmodel import delete, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings  # noqa: E402
from app.db import init_db, kv_set, session  # noqa: E402
from app.models import (  # noqa: E402
    Company,
    Draft,
    EmailCandidate,
    Embedding,
    Fact,
    OutreachEvent,
    Person,
    Run,
    Template,
)
from app.services import normalize as N  # noqa: E402

EXCLUDE = {"unsiloed ai", "leena ai"}
STAGES = {"pre-seed", "seed", "series-a", "series-b", "series-c+", "bootstrapped", "unknown"}

DEFAULT_TEMPLATES = {
    "outreach": "Hey {first_name}, I'm {my_name}, {my_year} at {my_college}. {why_them}\n\n"
    "{one_project_one_result}\n\n{ask}",
    "follow_up": "Hey {first_name}, bumping this up in case it got buried. {one_new_thing} {light_ask}",
    "thank_you": "Thanks a lot for the time today, {first_name}. {one_specific_takeaway} {next_step}",
}


class EduIn(BaseModel):
    institution: str
    degree: str | None = None
    field: str | None = None
    year: int | None = None


class FounderIn(BaseModel):
    name: str
    role: str = ""
    location: str | None = None
    education: list[EduIn] = Field(default_factory=list)
    past_companies: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    hometown: str | None = None
    bio: str | None = None
    links: dict = Field(default_factory=dict)
    public_email: str | None = None
    sources: list[str] = Field(min_length=1)

    @field_validator("education", mode="before")
    @classmethod
    def known_institutions(cls, v):
        return [e for e in (v or []) if isinstance(e, dict) and e.get("institution")]

    @field_validator("past_companies", "interests", mode="before")
    @classmethod
    def none_to_list(cls, v):
        return [x for x in (v or []) if x]

    @field_validator("links", mode="before")
    @classmethod
    def none_to_dict(cls, v):
        return {k: x for k, x in (v or {}).items() if x}


class CompanyIn(BaseModel):
    name: str
    website: str | None = None
    domain: str | None = None
    city: str | None = None
    sector: str = ""
    tags: list[str] = Field(default_factory=list)
    stage: str = "unknown"
    founded_year: int | None = None
    headcount_band: str | None = "unknown"
    yc_batch: str | None = None
    description: str = ""
    hiring_signal: str | None = None
    github_org: str | None = None
    why_work_here: str = ""
    rubric: dict = Field(default_factory=dict)
    sources: list[str] = Field(min_length=1)
    founders: list[FounderIn] = Field(min_length=1)

    @field_validator("stage", mode="before")
    @classmethod
    def stage_ok(cls, v):
        v = (v or "unknown").lower().replace(" ", "-")
        return v if v in STAGES else "unknown"

    @field_validator("tags", mode="before")
    @classmethod
    def tags_list(cls, v):
        return v or []


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def domain_of(c: CompanyIn) -> str:
    raw = c.domain or (urlparse(c.website).netloc if c.website else "")
    return raw.lower().removeprefix("www.").strip("/")


async def check_urls(urls: set[str], ua: str) -> dict[str, str]:
    results: dict[str, str] = {}
    sem = asyncio.Semaphore(12)
    async with httpx.AsyncClient(timeout=12, follow_redirects=True, headers={"User-Agent": ua}) as client:

        async def one(url: str) -> None:
            async with sem:
                try:
                    r = await client.get(url)
                    code = r.status_code
                    results[url] = (
                        "ok"
                        if code < 400
                        else ("blocked" if code in (401, 403, 429, 999) else f"http_{code}")
                    )
                except httpx.HTTPError as exc:
                    results[url] = f"error_{type(exc).__name__}"

        await asyncio.gather(*(one(u) for u in urls))
    return results


def load_batches(seed_dir: Path) -> tuple[list[CompanyIn], list[str]]:
    companies: dict[str, CompanyIn] = {}
    problems: list[str] = []
    for path in sorted(seed_dir.glob("batch_*.yaml")):
        for i, raw in enumerate(yaml.safe_load(path.read_text()) or []):
            try:
                c = CompanyIn.model_validate(raw)
            except ValidationError as exc:
                problems.append(f"{path.name}[{i}] {raw.get('name', '?')}: {exc.errors()[0]['msg']}")
                continue
            key = slugify(c.name.split("(")[0])
            if c.name.lower().split("(")[0].strip() in EXCLUDE:
                problems.append(f"excluded by curation: {c.name}")
                continue
            if key in companies:
                problems.append(f"duplicate merged: {c.name}")
                continue
            companies[key] = c
    return list(companies.values()), problems


def company_facts(cid: int, c: CompanyIn, src: str) -> list[Fact]:
    facts = [
        Fact(subject_type="company", subject_id=cid, kind="description", value=c.description, source_url=src)
    ]
    if c.sector:
        facts.append(
            Fact(subject_type="company", subject_id=cid, kind="sector", value=c.sector, source_url=src)
        )
    if c.hiring_signal:
        facts.append(
            Fact(
                subject_type="company",
                subject_id=cid,
                kind="hiring_signal",
                value=c.hiring_signal,
                source_url=src,
            )
        )
    if c.stage != "unknown":
        facts.append(
            Fact(subject_type="company", subject_id=cid, kind="stage", value=c.stage, source_url=src)
        )
    if c.founded_year:
        facts.append(
            Fact(
                subject_type="company",
                subject_id=cid,
                kind="founded",
                value=str(c.founded_year),
                source_url=src,
            )
        )
    if c.yc_batch:
        facts.append(
            Fact(
                subject_type="company",
                subject_id=cid,
                kind="yc_batch",
                value=f"YC {c.yc_batch}",
                source_url=src,
            )
        )
    if c.city:
        facts.append(Fact(subject_type="company", subject_id=cid, kind="city", value=c.city, source_url=src))
    return facts


def person_facts(pid: int, f: FounderIn, company_name: str, src: str) -> list[Fact]:
    out = [
        Fact(
            subject_type="person",
            subject_id=pid,
            kind="role",
            value=f"{f.role} at {company_name}",
            source_url=src,
        )
    ]
    for e in f.education:
        detail = " · ".join(str(x) for x in (e.degree, e.field, e.year) if x)
        out.append(
            Fact(
                subject_type="person",
                subject_id=pid,
                kind="education",
                value=e.institution,
                detail=detail,
                normalized=N.institution(e.institution),
                source_url=src,
            )
        )
    for pc in dict.fromkeys(f.past_companies):
        out.append(
            Fact(
                subject_type="person",
                subject_id=pid,
                kind="past_company",
                value=pc,
                normalized=N.company(pc),
                source_url=src,
            )
        )
    if f.location:
        out.append(
            Fact(
                subject_type="person",
                subject_id=pid,
                kind="location",
                value=f.location,
                normalized=N.city(f.location),
                source_url=src,
            )
        )
    if f.hometown:
        out.append(
            Fact(
                subject_type="person",
                subject_id=pid,
                kind="hometown",
                value=f.hometown,
                normalized=N.city(f.hometown),
                source_url=src,
            )
        )
    for interest in f.interests:
        out.append(
            Fact(subject_type="person", subject_id=pid, kind="interest", value=interest, source_url=src)
        )
    if f.bio:
        out.append(Fact(subject_type="person", subject_id=pid, kind="bio", value=f.bio, source_url=src))
    return out


def github_facts(cid: int, gh: dict) -> list[Fact]:
    top = gh["top_repo"]
    value = f"Open-source on GitHub: {top['name']} ({top['stars']:,} stars)"
    detail = f"{gh['public_repos']} public repos · {', '.join(gh['languages'])}"
    return [
        Fact(
            subject_type="company",
            subject_id=cid,
            kind="github",
            value=value,
            detail=detail,
            source_url=top["url"],
        )
    ]


def pick_source(sources: list[str], status: dict[str, str]) -> str:
    ranked = sorted(sources, key=lambda u: (status.get(u, "ok") != "ok", "linkedin.com" in u))
    return ranked[0]


async def main(check: bool, force: bool) -> None:
    settings = get_settings()
    init_db()
    with session() as s:
        if s.exec(select(Draft)).first() and not force:
            sys.exit(
                "Drafts exist; rebuilding would delete their founders. Re-run with --force to wipe outreach too."
            )
        if force:
            for model in (OutreachEvent, Draft, Run):
                s.exec(delete(model))
            s.commit()
    companies, problems = load_batches(settings.seed_dir)
    urls = {u for c in companies for u in c.sources + [s for f in c.founders for s in f.sources]}
    status = await check_urls(urls, settings.crawler_user_agent) if check else {}
    gh_path = settings.seed_dir / "github.json"
    github = {k: v for k, v in json.loads(gh_path.read_text()).items() if v} if gh_path.exists() else {}
    dead = {
        u
        for u, st in status.items()
        if st.startswith("http_404") or st.startswith("http_410") or st.startswith("error_ConnectError")
    }

    with session() as s:
        for model in (EmailCandidate, Fact, Person, Company):
            s.exec(delete(model))
        s.exec(delete(Embedding).where(Embedding.key.like("person:%")))
        s.commit()
        n_people = n_facts = 0
        dropped_entities: list[str] = []
        for c in companies:
            sources = [u for u in c.sources if u not in dead]
            if not sources:
                dropped_entities.append(f"{c.name}: all sources dead")
                continue
            src = pick_source(sources, status)
            row = Company(
                slug=slugify(c.name.split("(")[0]),
                name=c.name.split(" (")[0].strip(),
                website=c.website or "",
                domain=domain_of(c),
                city=c.city or "",
                sector=c.sector,
                tags=c.tags,
                stage=c.stage,
                founded_year=c.founded_year,
                headcount_band=c.headcount_band or "unknown",
                yc_batch=c.yc_batch,
                description=c.description,
                hiring_signal=c.hiring_signal,
                github_org=c.github_org,
                why_work_here=c.why_work_here,
                rubric=c.rubric,
                sources=sources,
            )
            s.add(row)
            s.flush()
            gh = github.get((c.github_org or "").strip().strip("/").split("/")[-1])
            if gh:
                row.github = gh
                s.add(row)
            facts = company_facts(row.id, c, src) + (github_facts(row.id, gh) if gh else [])
            for f in c.founders:
                fsources = [u for u in f.sources if u not in dead]
                if not fsources:
                    dropped_entities.append(f"{f.name} ({c.name}): all sources dead")
                    continue
                p = Person(
                    company_id=row.id,
                    name=f.name,
                    role=f.role,
                    location=f.location,
                    hometown=f.hometown,
                    bio=f.bio or "",
                    links=f.links,
                    public_email=f.public_email,
                    sources=fsources,
                )
                s.add(p)
                s.flush()
                n_people += 1
                facts += person_facts(p.id, f, row.name, pick_source(fsources, status))
            s.add_all(facts)
            n_facts += len(facts)
        for kind, body in DEFAULT_TEMPLATES.items():
            if not s.get(Template, kind):
                s.add(Template(kind=kind, body=body))
        s.commit()
        report = {
            "companies": len(companies)
            - sum(1 for d in dropped_entities if "all sources dead" in d and "(" not in d),
            "people": n_people,
            "facts": n_facts,
            "urls_checked": len(status),
            "url_status": {k: sum(1 for v in status.values() if v == k) for k in set(status.values())},
            "dead_urls": sorted(dead),
            "problems": problems,
            "dropped": dropped_entities,
        }
        kv_set(s, "build_report", report)
    print({k: v for k, v in report.items() if k not in ("dead_urls",)})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-urls", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.check_urls, args.force))
