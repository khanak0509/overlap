from collections import defaultdict

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlmodel import Session

from app.db import get_session
from app.graphs import ingest_profile
from app.models import Profile, UserFact
from app.services import normalize as N
from app.services.context import user_facts
from app.services.documents import extract_text

router = APIRouter(prefix="/profile", tags=["profile"])


class Answers(BaseModel):
    hometown: str = ""
    current_city: str = ""
    school: str = ""
    interests: str = ""
    goal: str = ""
    sectors: list[str] = []
    stages: list[str] = []
    cities: list[str] = []
    remote_ok: bool = True


class FactIn(BaseModel):
    kind: str
    value: str
    detail: str = ""


def normalized_for(kind: str, value: str) -> str:
    if kind in ("education", "school"):
        return N.institution(value)
    if kind == "experience":
        return N.company(value)
    if kind in ("location", "hometown"):
        return N.city(value)
    return value.lower()


def profile_payload(s: Session) -> dict:
    profile = s.get(Profile, 1) or Profile()
    grouped: dict[str, list] = defaultdict(list)
    for f in user_facts(s):
        grouped[f.kind].append(f.model_dump())
    return {
        "profile": profile.model_dump(exclude={"raw_text"}),
        "facts": grouped,
        "has_cv": bool(profile.raw_text),
    }


@router.get("")
def get_profile(s: Session = Depends(get_session)) -> dict:
    return profile_payload(s)


@router.post("/upload")
async def upload(file: UploadFile = File(...), s: Session = Depends(get_session)) -> dict:
    data = await file.read()
    if len(data) > 5_000_000:
        raise HTTPException(413, "file too large")
    text, links = extract_text(file.filename or "cv.pdf", data)
    if len(text) < 200:
        raise HTTPException(422, "could not read enough text from this file")
    profile = s.get(Profile, 1)
    answers = profile.answers if profile else {}
    try:
        await ingest_profile.graph.ainvoke({"text": text, "links": links, "answers": answers})
    except Exception as exc:
        raise HTTPException(503, f"extraction failed: {type(exc).__name__}: {exc}") from exc
    s.expire_all()
    return profile_payload(s)


@router.put("/answers")
async def save_answers(answers: Answers, s: Session = Depends(get_session)) -> dict:
    await ingest_profile.graph.ainvoke({"answers": answers.model_dump()})
    s.expire_all()
    return profile_payload(s)


@router.post("/facts")
def add_fact(body: FactIn, s: Session = Depends(get_session)) -> dict:
    row = UserFact(
        kind=body.kind,
        value=body.value,
        detail=body.detail,
        normalized=normalized_for(body.kind, body.value),
        source="manual",
    )
    s.add(row)
    s.commit()
    return row.model_dump()


@router.patch("/facts/{fact_id}")
def edit_fact(fact_id: int, body: FactIn, s: Session = Depends(get_session)) -> dict:
    row = s.get(UserFact, fact_id)
    if not row:
        raise HTTPException(404)
    row.kind, row.value, row.detail = body.kind, body.value, body.detail
    row.normalized, row.source = normalized_for(body.kind, body.value), "manual"
    s.add(row)
    s.commit()
    return row.model_dump()


@router.delete("/facts/{fact_id}")
def delete_fact(fact_id: int, s: Session = Depends(get_session)) -> dict:
    row = s.get(UserFact, fact_id)
    if row:
        s.delete(row)
        s.commit()
    return {"ok": True}
