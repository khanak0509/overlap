from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app.db import get_session, kv_get, kv_set
from app.models import Company, Draft, OutreachEvent, Person, now
from app.runtime import start_draft
from app.services import inbox, tracking

router = APIRouter(prefix="/outreach", tags=["outreach"])


class StageIn(BaseModel):
    stage: str = Field(pattern="^(new|drafted|sent|replied|meeting|closed)$")
    note: str = ""


class ClockIn(BaseModel):
    offset_days: int = Field(ge=0, le=60)


@router.get("/board")
def board(s: Session = Depends(get_session)) -> dict:
    people = [p for p in s.exec(select(Person)) if p.stage != "new"]
    companies = {c.id: c for c in s.exec(select(Company))}
    last: dict[int, OutreachEvent] = {}
    for e in s.exec(select(OutreachEvent).order_by(OutreachEvent.at)):
        last[e.person_id] = e
    drafts: dict[int, Draft] = {}
    for d in s.exec(select(Draft).order_by(Draft.id)):
        drafts[d.person_id] = d
    today = tracking.clock(s)
    due = {d["person_id"] for d in tracking.due_follow_ups(s)}
    columns: dict[str, list] = {k: [] for k in tracking.STAGES}
    for p in people:
        e = last.get(p.id)
        c = companies[p.company_id]
        d = drafts.get(p.id)
        columns.setdefault(p.stage, []).append(
            {
                "person_id": p.id,
                "name": p.name,
                "role": p.role,
                "company": c.name,
                "domain": c.domain,
                "last_event": e.type if e else None,
                "last_at": e.at.isoformat() if e else None,
                "age_days": (today - (p.stage_at or now())).days,
                "subject": d.subject if d else "",
                "draft_id": d.id if d else None,
                "draft_status": d.status if d else None,
                "follow_up_due": p.id in due,
            }
        )
    return {"columns": columns, "order": tracking.STAGES}


@router.post("/{person_id}/stage")
def set_stage(person_id: int, body: StageIn, s: Session = Depends(get_session)) -> dict:
    p = s.get(Person, person_id)
    if not p:
        raise HTTPException(404)
    p.stage, p.stage_at = body.stage, now()
    s.add_all(
        [
            p,
            OutreachEvent(
                person_id=p.id,
                type=body.stage if body.stage != "new" else "closed",
                meta={"manual": True, "note": body.note},
            ),
        ]
    )
    s.commit()
    return {"ok": True}


@router.get("/events")
def events(person_id: int | None = None, limit: int = 100, s: Session = Depends(get_session)) -> list[dict]:
    q = select(OutreachEvent).order_by(OutreachEvent.at.desc()).limit(limit)
    if person_id:
        q = q.where(OutreachEvent.person_id == person_id)
    people = {p.id: p for p in s.exec(select(Person))}
    return [{**e.model_dump(), "person": people[e.person_id].name} for e in s.exec(q)]


@router.get("/analytics")
def analytics(s: Session = Depends(get_session)) -> dict:
    return tracking.analytics(s)


@router.get("/due")
def due(s: Session = Depends(get_session)) -> list[dict]:
    people = {p.id: p for p in s.exec(select(Person))}
    companies = {c.id: c for c in s.exec(select(Company))}
    return [
        {
            **d,
            "name": people[d["person_id"]].name,
            "company": companies[people[d["person_id"]].company_id].name,
        }
        for d in tracking.due_follow_ups(s)
    ]


@router.post("/due/{person_id}/draft")
def draft_follow_up(person_id: int) -> dict:
    d = start_draft(person_id, "follow_up")
    return {"id": d.id}


@router.post("/sync-replies")
async def sync_replies() -> dict:
    try:
        return await inbox.sync_replies()
    except Exception as exc:
        raise HTTPException(502, f"IMAP error: {type(exc).__name__}: {exc}") from exc


@router.get("/clock")
def get_clock(s: Session = Depends(get_session)) -> dict:
    return {"offset_days": kv_get(s, "clock").get("offset_days", 0), "today": tracking.clock(s).isoformat()}


@router.put("/clock")
def set_clock(body: ClockIn, s: Session = Depends(get_session)) -> dict:
    kv_set(s, "clock", {"offset_days": body.offset_days})
    return get_clock(s)
