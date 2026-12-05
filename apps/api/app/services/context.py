from collections import defaultdict

from sqlmodel import Session, select

from app import llm
from app.db import kv_get
from app.models import Company, Fact, Person, Profile, UserFact
from app.services import matching as M
from app.services import normalize as N

USER_KEY = "user:profile"
PERSON_FACT_KINDS = {"role", "education", "past_company", "location", "hometown", "interest", "bio"}


def user_facts(s: Session) -> list[UserFact]:
    return list(s.exec(select(UserFact).order_by(UserFact.kind, UserFact.id)))


def user_embedding_text(s: Session) -> str:
    profile = s.get(Profile, 1) or Profile()
    facts = user_facts(s)
    by_kind = defaultdict(list)
    for f in facts:
        by_kind[f.kind].append(f)
    parts = [profile.headline, *(f.value for f in by_kind["goal"])]
    parts += [f"{f.value}: {f.detail}" for f in by_kind["project"]]
    parts += [f"{f.value} {f.detail}" for f in by_kind["experience"]]
    parts.append("Skills: " + ", ".join(f.value for f in by_kind["skill"][:30]))
    return "\n".join(p for p in parts if p)


def company_embedding_text(company: Company, person: Person) -> str:
    return "\n".join(
        filter(
            None,
            [
                f"{company.name}: {company.description}",
                f"Sector: {company.sector}",
                "Tags: " + ", ".join(company.tags),
                company.why_work_here,
                (company.github or {}).get("top_repo", {}).get("description", ""),
                person.bio,
            ],
        )
    )


def user_view(s: Session) -> M.UserView:
    profile = s.get(Profile, 1) or Profile()
    prefs = profile.preferences or {}
    view = M.UserView(
        sectors=set(prefs.get("sectors") or []),
        stages=set(prefs.get("stages") or []),
        cities={N.city(c) for c in prefs.get("cities") or []},
        remote_ok=bool(prefs.get("remote_ok", True)),
    )
    for f in user_facts(s):
        if f.kind == "education":
            view.educations.append((f.id, f.normalized or N.institution(f.value)))
        elif f.kind == "experience":
            view.companies.append((f.id, f.normalized or N.company(f.value)))
        elif f.kind == "hometown":
            view.hometown = (f.id, f.value)
        elif f.kind == "location":
            view.current_city = (f.id, f.value)
        elif f.kind == "interest":
            view.interests.append((f.id, f.value))
        elif f.kind == "school":
            view.educations.append((f.id, f.normalized or N.institution(f.value)))
    text = user_embedding_text(s)
    if text.strip():
        try:
            view.vector = llm.embed_many(s, {USER_KEY: text}, kind="query")[USER_KEY]
        except Exception:
            view.vector = None
    return view


def person_facts(s: Session) -> dict[int, list[Fact]]:
    out: dict[int, list[Fact]] = defaultdict(list)
    for f in s.exec(select(Fact).where(Fact.subject_type == "person")):
        out[f.subject_id].append(f)
    return out


def company_facts(s: Session) -> dict[int, list[Fact]]:
    out: dict[int, list[Fact]] = defaultdict(list)
    for f in s.exec(select(Fact).where(Fact.subject_type == "company")):
        out[f.subject_id].append(f)
    return out


def person_views(s: Session, with_vectors: bool = True) -> list[M.PersonView]:
    people = list(s.exec(select(Person)))
    companies = {c.id: c for c in s.exec(select(Company))}
    pfacts, cfacts = person_facts(s), company_facts(s)
    vectors: dict = {}
    if with_vectors:
        try:
            vectors = llm.embed_many(
                s, {f"person:{p.id}": company_embedding_text(companies[p.company_id], p) for p in people}
            )
        except Exception:
            vectors = {}
    views = []
    for p in people:
        c = companies[p.company_id]
        view = M.PersonView(
            person_id=p.id,
            company_id=c.id,
            company_city=c.city,
            stage=c.stage,
            rubric=c.rubric or {},
            vector=vectors.get(f"person:{p.id}"),
        )
        view.company_keywords = N.tokens(" ".join([c.sector, " ".join(c.tags), c.description]))
        view.company_keywords |= {t for tag in c.tags for t in tag.split("-")}
        for f in pfacts.get(p.id, []):
            if f.kind == "education":
                view.educations.append((f.id, f.normalized))
            elif f.kind == "past_company":
                view.companies.append((f.id, f.normalized))
            elif f.kind == "hometown":
                view.hometown = (f.id, f.value)
            elif f.kind == "location":
                view.location = (f.id, f.value)
            elif f.kind == "interest":
                view.interests.append((f.id, f.value))
        hiring = next((f for f in cfacts.get(c.id, []) if f.kind == "hiring_signal"), None)
        view.hiring_fact_id = hiring.id if hiring else None
        gh = next((f for f in cfacts.get(c.id, []) if f.kind == "github"), None)
        view.github_fact_id = gh.id if gh else None
        views.append(view)
    return views


def weights(s: Session) -> dict:
    return {**M.DEFAULT_WEIGHTS, **kv_get(s, "ranking_weights")}


def ranked(s: Session, custom_weights: dict | None = None) -> list[M.Scored]:
    return M.rank(user_view(s), person_views(s), custom_weights or weights(s))


def format_user_facts(facts: list[UserFact]) -> str:
    skip = {"skill", "link", "preference"}
    lines = [
        f"[U{f.id}] {f.kind}: {f.value}" + (f" — {f.detail}" if f.detail else "")
        for f in facts
        if f.kind not in skip
    ]
    skills = [f.value for f in facts if f.kind == "skill"][:25]
    if skills:
        lines.append("(skills, not citable) " + ", ".join(skills))
    return "\n".join(lines)


def format_external_facts(person: Person, company: Company, pfacts: list[Fact], cfacts: list[Fact]) -> str:
    lines = [
        f"[F{f.id}] {person.name} · {f.kind}: {f.value}" + (f" ({f.detail})" if f.detail else "")
        for f in pfacts
    ]
    lines += [f"[F{f.id}] {company.name} · {f.kind}: {f.value}" for f in cfacts]
    return "\n".join(lines)


def fact_texts(s: Session, ids: list[str]) -> dict[str, str]:
    out = {}
    for ref in ids:
        if len(ref) < 2 or not ref[1:].isdigit():
            continue
        num = int(ref[1:])
        if ref[0] == "U" and (u := s.get(UserFact, num)):
            out[ref] = f"{u.kind}: {u.value} {u.detail}"
        elif ref[0] == "F" and (f := s.get(Fact, num)):
            out[ref] = f"{f.kind}: {f.value} {f.detail}"
    return out
