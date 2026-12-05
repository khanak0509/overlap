from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from app.db import get_session, kv_set
from app.models import Company, Draft, EmailCandidate, Fact, OutreachEvent, Person
from app.services import matching as M
from app.services.context import ranked, weights

router = APIRouter(tags=["people"])


def best_emails(s: Session) -> dict[int, EmailCandidate]:
    return {e.person_id: e for e in s.exec(select(EmailCandidate).where(EmailCandidate.is_best.is_(True)))}  # noqa: E712


def company_card(c: Company) -> dict:
    return c.model_dump(
        include={
            "id",
            "slug",
            "name",
            "domain",
            "website",
            "city",
            "sector",
            "tags",
            "stage",
            "founded_year",
            "headcount_band",
            "yc_batch",
            "hiring_signal",
            "github_org",
        }
    )


@router.get("/people")
def list_people(s: Session = Depends(get_session)) -> dict:
    scored = ranked(s)
    people = {p.id: p for p in s.exec(select(Person))}
    companies = {c.id: c for c in s.exec(select(Company))}
    emails = best_emails(s)
    rows = []
    for rank, sc in enumerate(scored, 1):
        p = people[sc.person_id]
        e = emails.get(p.id)
        rows.append(
            {
                "rank": rank,
                "id": p.id,
                "name": p.name,
                "role": p.role,
                "location": p.location,
                "company": company_card(companies[p.company_id]),
                "score": sc.score,
                "breakdown": sc.breakdown,
                "reasons": [r.as_dict() for r in sc.reasons],
                "email": {"address": e.address, "status": e.status, "confidence": e.confidence}
                if e
                else None,
                "stage": p.stage,
                "links": p.links,
            }
        )
    return {"people": rows, "weights": weights(s), "total": len(rows)}


@router.get("/people/{person_id}")
def person_detail(person_id: int, s: Session = Depends(get_session)) -> dict:
    p = s.get(Person, person_id)
    if not p:
        raise HTTPException(404)
    c = s.get(Company, p.company_id)
    scored = next((x for x in ranked(s) if x.person_id == person_id), None)
    pfacts = s.exec(select(Fact).where(Fact.subject_type == "person", Fact.subject_id == p.id)).all()
    cfacts = s.exec(select(Fact).where(Fact.subject_type == "company", Fact.subject_id == c.id)).all()
    grouped = defaultdict(list)
    for f in pfacts:
        grouped[f.kind].append(f.model_dump())
    colleagues = s.exec(select(Person).where(Person.company_id == c.id, Person.id != p.id)).all()
    return {
        "person": p.model_dump(),
        "company": c.model_dump(),
        "facts": grouped,
        "company_facts": [f.model_dump() for f in cfacts],
        "score": scored.score if scored else None,
        "breakdown": scored.breakdown if scored else {},
        "reasons": [r.as_dict() for r in scored.reasons] if scored else [],
        "emails": [
            e.model_dump()
            for e in s.exec(
                select(EmailCandidate)
                .where(EmailCandidate.person_id == p.id)
                .order_by(EmailCandidate.confidence.desc())
            )
        ],
        "drafts": [
            d.model_dump(include={"id", "kind", "subject", "status", "created_at", "updated_at"})
            for d in s.exec(select(Draft).where(Draft.person_id == p.id).order_by(Draft.id.desc()))
        ],
        "events": [
            e.model_dump()
            for e in s.exec(
                select(OutreachEvent).where(OutreachEvent.person_id == p.id).order_by(OutreachEvent.at.desc())
            )
        ],
        "colleagues": [{"id": x.id, "name": x.name, "role": x.role} for x in colleagues],
    }


@router.get("/companies")
def list_companies(s: Session = Depends(get_session)) -> list[dict]:
    founders = defaultdict(list)
    for p in s.exec(select(Person)):
        founders[p.company_id].append({"id": p.id, "name": p.name, "role": p.role, "stage": p.stage})
    return [
        {
            **company_card(c),
            "description": c.description,
            "why_work_here": c.why_work_here,
            "rubric": c.rubric,
            "github": c.github,
            "founders": founders[c.id],
            "sources": c.sources,
        }
        for c in s.exec(select(Company).order_by(Company.name))
    ]


class Weights(BaseModel):
    commonality: float
    semantic: float
    preference: float
    signal: float


@router.get("/ranking/weights")
def get_weights(s: Session = Depends(get_session)) -> dict:
    return {"weights": weights(s), "defaults": M.DEFAULT_WEIGHTS}


@router.put("/ranking/weights")
def set_weights(body: Weights, s: Session = Depends(get_session)) -> dict:
    kv_set(s, "ranking_weights", body.model_dump())
    return {"weights": weights(s)}
