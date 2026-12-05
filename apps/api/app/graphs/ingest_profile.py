import contextlib
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from sqlmodel import delete

from app import llm
from app.db import session
from app.models import Profile, UserFact, now
from app.prompts import EXTRACT_PROFILE
from app.schemas import ProfileExtraction
from app.services import normalize as N
from app.services.context import USER_KEY, user_embedding_text


class IngestState(TypedDict, total=False):
    text: str
    links: list[str]
    answers: dict
    extraction: dict
    facts: list[dict]
    fact_count: int


def join_unique(*parts) -> str:
    kept: list[str] = []
    for part in (str(p).strip() for p in parts if p):
        if part and not any(part.lower().rstrip(".") in k.lower() for k in kept):
            kept.append(part)
    return " · ".join(kept)


def canonical_link(link: str) -> str:
    link = link.strip()
    if not link or link.startswith("mailto:") or "@" in link.split("/")[0]:
        return ""
    link = link.split("://", 1)[-1].removeprefix("www.")
    return link.rstrip("/").lower()


def route_start(state: IngestState) -> str:
    return "extract" if state.get("text", "").strip() else "to_facts"


async def extract(state: IngestState) -> IngestState:
    chain = EXTRACT_PROFILE | llm.structured(ProfileExtraction, "gen", 0.0)
    result: ProfileExtraction = await chain.ainvoke({"text": state["text"][:14000]})
    return {"extraction": result.model_dump()}


def fact(kind: str, value: str, detail: str = "", normalized: str = "", source: str = "cv") -> dict:
    return {
        "kind": kind,
        "value": value.strip(),
        "detail": detail.strip(),
        "normalized": normalized,
        "source": source,
    }


def to_facts(state: IngestState) -> IngestState:
    ex = state.get("extraction") or {}
    facts: list[dict] = []
    for e in ex.get("education", []):
        detail = join_unique(e.get("degree"), e.get("field"), e.get("end_year"))
        facts.append(fact("education", e["institution"], detail, N.institution(e["institution"])))
    for x in ex.get("experience", []):
        detail = join_unique(x.get("title"), x.get("period"), x.get("highlight"))
        facts.append(fact("experience", x["company"], detail, N.company(x["company"])))
    for p in ex.get("projects", []):
        detail = join_unique(p.get("summary"), p.get("highlight"))
        facts.append(fact("project", p["name"], detail))
    for skill in dict.fromkeys(ex.get("skills", [])):
        facts.append(fact("skill", skill, normalized=skill.lower()))
    for interest in ex.get("interests", []):
        facts.append(fact("interest", interest))
    for achievement in ex.get("achievements", []):
        facts.append(fact("achievement", achievement))
    if ex.get("current_location"):
        facts.append(fact("location", ex["current_location"], normalized=N.city(ex["current_location"])))
    links = {}
    for link in [*ex.get("links", []), *state.get("links", [])]:
        key = canonical_link(link)
        if key and key not in links:
            links[key] = link if link.startswith("http") else f"https://{link}"
    for link in links.values():
        facts.append(fact("link", link))

    answers = state.get("answers") or {}
    if answers.get("hometown"):
        facts.append(
            fact("hometown", answers["hometown"], normalized=N.city(answers["hometown"]), source="answer")
        )
    if answers.get("school"):
        facts.append(
            fact("school", answers["school"], normalized=N.institution(answers["school"]), source="answer")
        )
    for interest in [i.strip() for i in (answers.get("interests") or "").split(",") if i.strip()]:
        facts.append(fact("interest", interest, source="answer"))
    if answers.get("goal"):
        facts.append(fact("goal", answers["goal"], source="answer"))
    if answers.get("current_city"):
        facts.append(
            fact(
                "location",
                answers["current_city"],
                normalized=N.city(answers["current_city"]),
                source="answer",
            )
        )
    return {"facts": facts}


def persist(state: IngestState) -> IngestState:
    ex = state.get("extraction") or {}
    answers = state.get("answers") or {}
    with session() as s:
        sources = ["answer"] + (["cv"] if ex else [])
        s.exec(delete(UserFact).where(UserFact.source.in_(sources)))
        manual = {(f.kind, f.value.lower()) for f in s.exec(UserFact.__table__.select()).all()}  # type: ignore[attr-defined]
        rows = [UserFact(**f) for f in state["facts"] if (f["kind"], f["value"].lower()) not in manual]
        s.add_all(rows)
        profile = s.get(Profile, 1) or Profile(id=1)
        if ex:
            profile.name = ex.get("name") or profile.name
            profile.email = ex.get("email") or profile.email
            profile.headline = ex.get("headline") or profile.headline
            profile.raw_text = state.get("text", "")
        if answers:
            profile.answers = answers
            profile.preferences = {
                "sectors": answers.get("sectors") or [],
                "stages": answers.get("stages") or [],
                "cities": answers.get("cities") or [],
                "remote_ok": answers.get("remote_ok", True),
            }
        profile.updated_at = now()
        s.add(profile)
        s.commit()
        return {"fact_count": len(rows)}


def embed(state: IngestState) -> IngestState:
    with session() as s:
        text = user_embedding_text(s)
        if text.strip():
            with contextlib.suppress(Exception):
                llm.embed_many(s, {USER_KEY: text}, kind="query")
    return {}


def build():
    g = StateGraph(IngestState)
    g.add_node("extract", extract)
    g.add_node("to_facts", to_facts)
    g.add_node("persist", persist)
    g.add_node("embed", embed)
    g.add_conditional_edges(START, route_start, ["extract", "to_facts"])
    g.add_edge("extract", "to_facts")
    g.add_edge("to_facts", "persist")
    g.add_edge("persist", "embed")
    g.add_edge("embed", END)
    return g.compile()


graph = build()
