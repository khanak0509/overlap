import math
from dataclasses import dataclass, field

import numpy as np

from app.services import normalize as N

DEFAULT_WEIGHTS = {"commonality": 0.40, "semantic": 0.25, "preference": 0.20, "signal": 0.15}

SECTOR_KEYWORDS = {
    "ai": {
        "ai",
        "llm",
        "llms",
        "genai",
        "agents",
        "agent",
        "agentic",
        "ml",
        "evals",
        "eval",
        "rag",
        "voice",
        "models",
        "foundation",
        "rl",
        "inference",
        "nlp",
        "copilot",
    },
    "devtools": {
        "devtools",
        "developer",
        "developers",
        "infra",
        "infrastructure",
        "observability",
        "sre",
        "open-source",
        "opensource",
        "testing",
        "api",
        "apis",
        "platform",
        "data",
        "security",
        "cloud",
        "incident",
        "monitoring",
        "low-code",
    },
    "fintech": {"fintech", "payments", "banking", "bfsi", "lending", "insurance", "saas", "b2b"},
    "consumer": {"consumer", "edtech", "education", "hiring", "recruiting", "careers", "social", "creator"},
}

STAGE_ORDER = ["pre-seed", "seed", "series-a", "series-b", "series-c+"]

REASON_WEIGHTS = {
    "same_institution": 1.0,
    "same_company": 0.9,
    "same_hometown": 0.6,
    "institution_network": 0.3,
    "same_state": 0.3,
    "shared_interest": 0.4,
    "same_city": 0.2,
}


@dataclass
class Reason:
    kind: str
    label: str
    strength: float
    user_fact_id: int | None = None
    fact_id: int | None = None

    def as_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class UserView:
    educations: list[tuple[int, str]] = field(default_factory=list)
    companies: list[tuple[int, str]] = field(default_factory=list)
    hometown: tuple[int, str] | None = None
    current_city: tuple[int, str] | None = None
    interests: list[tuple[int, str]] = field(default_factory=list)
    sectors: set[str] = field(default_factory=set)
    stages: set[str] = field(default_factory=set)
    cities: set[str] = field(default_factory=set)
    remote_ok: bool = True
    vector: np.ndarray | None = None


@dataclass
class PersonView:
    person_id: int
    company_id: int
    educations: list[tuple[int, str]] = field(default_factory=list)
    companies: list[tuple[int, str]] = field(default_factory=list)
    hometown: tuple[int, str] | None = None
    location: tuple[int, str] | None = None
    interests: list[tuple[int, str]] = field(default_factory=list)
    company_city: str = ""
    company_keywords: set[str] = field(default_factory=set)
    stage: str = "unknown"
    hiring_fact_id: int | None = None
    github_fact_id: int | None = None
    rubric: dict = field(default_factory=dict)
    vector: np.ndarray | None = None


@dataclass
class Scored:
    person_id: int
    score: float
    breakdown: dict
    reasons: list[Reason]


def saturate(x: float) -> float:
    return 1 - math.exp(-1.2 * x)


def commonality(user: UserView, person: PersonView) -> tuple[float, list[Reason]]:
    reasons: list[Reason] = []
    matched_institutions: set[str] = set()
    for ufid, uedu in user.educations:
        for pfid, pedu in person.educations:
            if N.same(uedu, pedu) and pedu not in matched_institutions:
                matched_institutions.add(pedu)
                reasons.append(
                    Reason("same_institution", f"{N.pretty_institution(pedu)} alum", 1.0, ufid, pfid)
                )
    if not matched_institutions:
        for ufid, uedu in user.educations:
            net = N.institution_network(uedu)
            if not net:
                continue
            hit = next((p for p in person.educations if N.institution_network(p[1]) == net), None)
            if hit:
                reasons.append(
                    Reason(
                        "institution_network",
                        f"Fellow {net} ({N.pretty_institution(hit[1])})",
                        0.3,
                        ufid,
                        hit[0],
                    )
                )
                break
    for ufid, ucomp in user.companies:
        for pfid, pcomp in person.companies:
            if N.same(ucomp, pcomp, 95):
                reasons.append(Reason("same_company", f"Both worked at {pcomp.title()}", 0.9, ufid, pfid))
    if user.hometown and person.hometown:
        if N.same(N.city(user.hometown[1]), N.city(person.hometown[1])):
            reasons.append(
                Reason(
                    "same_hometown",
                    f"Both from {person.hometown[1]}",
                    0.6,
                    user.hometown[0],
                    person.hometown[0],
                )
            )
        elif (s := N.state_of(user.hometown[1])) and s == N.state_of(person.hometown[1]):
            reasons.append(
                Reason("same_state", f"Both from {s.title()}", 0.3, user.hometown[0], person.hometown[0])
            )
    if (
        user.current_city
        and person.location
        and N.same(N.city(user.current_city[1]), N.city(person.location[1]))
    ):
        reasons.append(
            Reason(
                "same_city", f"Both in {person.location[1]}", 0.2, user.current_city[0], person.location[0]
            )
        )
    for ufid, uint in user.interests:
        utok = N.tokens(uint)
        for pfid, pint in person.interests:
            if utok & N.tokens(pint) or N.same(uint.lower(), pint.lower(), 85):
                reasons.append(Reason("shared_interest", f"Both into {pint}", 0.4, ufid, pfid))
    total = sum(REASON_WEIGHTS[r.kind] for r in reasons)
    reasons.sort(key=lambda r: -r.strength)
    return saturate(total), reasons


def cosine(a: np.ndarray | None, b: np.ndarray | None) -> float:
    if a is None or b is None:
        return 0.0
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(a @ b / denom) if denom else 0.0


def semantic(user: UserView, person: PersonView) -> float:
    sim = cosine(user.vector, person.vector)
    return float(np.clip((sim - 0.35) / 0.45, 0, 1))


def preference(user: UserView, person: PersonView) -> tuple[float, list[Reason]]:
    reasons: list[Reason] = []
    parts: list[float] = []
    if user.sectors:
        wanted = set().union(*(SECTOR_KEYWORDS.get(s, {s}) for s in user.sectors))
        overlap = len(wanted & person.company_keywords)
        parts.append(min(1.0, overlap / 3))
        if overlap >= 2:
            reasons.append(Reason("sector_fit", "Works on what you want to build", 0.5))
    if user.stages:
        if person.stage in user.stages:
            parts.append(1.0)
        elif person.stage in STAGE_ORDER and any(s in STAGE_ORDER for s in user.stages):
            gap = min(
                abs(STAGE_ORDER.index(person.stage) - STAGE_ORDER.index(s))
                for s in user.stages
                if s in STAGE_ORDER
            )
            parts.append(max(0.0, 1 - 0.35 * gap))
        else:
            parts.append(0.4)
    if user.cities:
        parts.append(1.0 if N.city(person.company_city) in user.cities else (0.7 if user.remote_ok else 0.2))
    return (sum(parts) / len(parts) if parts else 0.5), reasons


def signal(person: PersonView) -> tuple[float, list[Reason]]:
    reasons: list[Reason] = []
    score = 0.0
    if person.hiring_fact_id:
        score += 0.5
        reasons.append(Reason("hiring", "Hiring now", 0.5, None, person.hiring_fact_id))
    if person.github_fact_id:
        score += 0.1
        reasons.append(Reason("open_source", "Builds in the open", 0.2, None, person.github_fact_id))
    if person.rubric:
        values = [v for v in person.rubric.values() if isinstance(v, (int, float))]
        if values:
            score += 0.5 * (sum(values) / len(values)) / 5
    return min(score, 1.0), reasons


def score(user: UserView, person: PersonView, weights: dict | None = None) -> Scored:
    w = {**DEFAULT_WEIGHTS, **(weights or {})}
    total_w = sum(w.values()) or 1.0
    c, c_reasons = commonality(user, person)
    s = semantic(user, person)
    p, p_reasons = preference(user, person)
    g, g_reasons = signal(person)
    breakdown = {"commonality": c, "semantic": s, "preference": p, "signal": g}
    total = sum(w[k] * breakdown[k] for k in breakdown) / total_w
    return Scored(
        person.person_id,
        round(total * 100, 1),
        {k: round(v, 3) for k, v in breakdown.items()},
        c_reasons + p_reasons + g_reasons,
    )


def rank(user: UserView, people: list[PersonView], weights: dict | None = None) -> list[Scored]:
    scored = [score(user, p, weights) for p in people]
    scored.sort(key=lambda x: (-x.score, x.person_id))
    return scored
