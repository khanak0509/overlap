import math
import re
from collections import defaultdict
from datetime import date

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


ORDINAL = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th", 5: "5th"}


def study_year(detail: str, today: date | None = None) -> str:
    today = today or date.today()
    years = [int(y) for y in re.findall(r"\b(20\d\d)\b", detail)]
    if not years:
        return ""
    session_end = today.year + (1 if today.month >= 7 else 0)
    if max(years) < session_end:
        return f"graduated {max(years)}"
    year = 4 - (max(years) - session_end)
    return f"currently {ORDINAL[year]} year, graduating {max(years)}" if year in ORDINAL else ""


def fact_line(f: UserFact) -> str:
    detail = f.detail
    if f.kind == "education" and (note := study_year(f.detail)):
        detail = f"{detail} · {note}" if detail else note
    return f"{f.kind}: {f.value}" + (f" — {detail}" if detail else "")


def sender_line(s: Session, facts: list[UserFact]) -> str:
    profile = s.get(Profile, 1) or Profile()
    first = (profile.name or "").split(" ")[0]
    edu = next((f for f in facts if f.kind == "education"), None)
    if not edu:
        return first
    year = study_year(edu.detail).split(",")[0].removeprefix("currently ")
    college = N.pretty_institution(edu.normalized or edu.value) or edu.value
    who = f"a {year.replace(' ', '-')} student" if year and not year.startswith("graduated") else "a graduate"
    return f"{first}, {who} at {college} [U{edu.id}]"


def connection_lines(s: Session, reasons: list[M.Reason], person: Person) -> str:
    lines = []
    for r in reasons:
        mine = s.get(UserFact, r.user_fact_id) if r.user_fact_id else None
        theirs = s.get(Fact, r.fact_id) if r.fact_id else None
        if not mine or not theirs:
            continue
        lines.append(
            f"[U{mine.id}] ↔ [F{theirs.id}] {r.label}: I have {mine.kind} '{mine.value}'; "
            f"{person.name} has {theirs.kind} '{theirs.value}'. Describe it exactly like that, never as "
            f"if I share their exact {theirs.kind} unless the two values match."
        )
    return "\n".join(lines) or "none"


STOPWORDS = set(
    [
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "has",
        "have",
        "in",
        "into",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "our",
        "over",
        "so",
        "than",
        "that",
        "the",
        "their",
        "them",
        "they",
        "this",
        "through",
        "to",
        "up",
        "was",
        "we",
        "were",
        "where",
        "which",
        "while",
        "who",
        "will",
        "with",
        "you",
        "your",
        "ai",
        "built",
        "using",
        "based",
        "help",
        "helps",
        "platform",
        "startup",
        "company",
        "team",
        "teams",
    ]
)


def terms(text: str) -> set[str]:
    out = set()
    for word in re.findall(r"[a-z0-9]+", text.lower().replace("-", " ")):
        word = word[:-1] if len(word) > 3 and word.endswith("s") else word
        if len(word) >= 2 and word not in STOPWORDS:
            out.add(word)
    return out


def relevant_work(s: Session, facts: list[UserFact], company: Company, person: Person) -> list[str]:
    work = [f for f in facts if f.kind in ("project", "experience")]
    if not work:
        return []
    about = f"{company.name}: {company.description}. Tags: {', '.join(company.tags)}"
    docs = {f.id: terms(f"{f.value} {f.detail}") for f in work}
    wanted = terms(about)

    def lexical(f: UserFact) -> float:
        return sum(
            math.log((len(work) + 1) / (1 + sum(w in d for d in docs.values()))) for w in wanted & docs[f.id]
        )

    try:
        query = llm.embed_many(s, {f"company:{company.id}:q": about}, "query")
        vectors = llm.embed_many(
            s, {f"userfact:{f.id}": f"{f.value}. {f.detail.split('. ')[0]}" for f in work}
        )
        q = next(iter(query.values()))
        semantic = {f.id: M.cosine(q, vectors[f"userfact:{f.id}"]) for f in work}
    except Exception:
        semantic = {f.id: 0.0 for f in work}
    ranked = sorted(work, key=lambda f: -(semantic[f.id] + 0.04 * lexical(f)))
    return [f"U{f.id}" for f in ranked]


def format_user_facts(facts: list[UserFact]) -> str:
    skip = {"skill", "link", "preference"}
    lines = [f"[U{f.id}] {fact_line(f)}" for f in facts if f.kind not in skip]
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
            out[ref] = f"(about me, the sender) {fact_line(u)}"
        elif ref[0] == "F" and (f := s.get(Fact, num)):
            model = Person if f.subject_type == "person" else Company
            subject = s.get(model, f.subject_id)
            out[ref] = f"(about {subject.name if subject else 'them'}) {f.kind}: {f.value} {f.detail}".strip()
    return out
