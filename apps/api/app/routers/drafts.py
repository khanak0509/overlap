from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app.db import get_session
from app.models import Company, Draft, Fact, Person, Run, Template, UserFact, now
from app.runtime import resume_draft, start_draft
from app.services import preflight

router = APIRouter(tags=["drafts"])


class DraftIn(BaseModel):
    person_id: int
    kind: str = Field(default="outreach", pattern="^(outreach|follow_up)$")
    instruction: str = ""


class BatchIn(BaseModel):
    person_ids: list[int] = Field(min_length=1, max_length=25)


class DraftEdit(BaseModel):
    subject: str
    body: str


class Decision(BaseModel):
    action: str = Field(pattern="^(send|regenerate|discard)$")
    instruction: str = ""


class TemplateIn(BaseModel):
    body: str


def citations(s: Session, sentences: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for ref in {i for st in sentences for i in st.get("fact_ids", [])}:
        num = int(ref[1:]) if ref[1:].isdigit() else -1
        if ref.startswith("U") and (u := s.get(UserFact, num)):
            out[ref] = {
                "who": "you",
                "kind": u.kind,
                "value": u.value,
                "detail": u.detail,
                "source": f"your {u.source}",
                "url": None,
            }
        elif ref.startswith("F") and (f := s.get(Fact, num)):
            out[ref] = {
                "who": f.subject_type,
                "kind": f.kind,
                "value": f.value,
                "detail": f.detail,
                "source": f.source_url,
                "url": f.source_url,
                "retrieved_at": f.retrieved_at.isoformat(),
            }
    return out


def draft_row(s: Session, d: Draft) -> dict:
    p = s.get(Person, d.person_id)
    c = s.get(Company, p.company_id)
    return {
        **d.model_dump(exclude={"sentences", "hooks"}),
        "person": {"id": p.id, "name": p.name, "role": p.role, "stage": p.stage},
        "company": {"id": c.id, "name": c.name, "domain": c.domain},
    }


@router.post("/drafts")
def create(body: DraftIn) -> dict:
    d = start_draft(body.person_id, body.kind, body.instruction)
    return {"id": d.id, "status": d.status}


@router.post("/drafts/batch")
def batch(body: BatchIn, s: Session = Depends(get_session)) -> dict:
    busy = {
        d.person_id for d in s.exec(select(Draft).where(Draft.status.in_(["queued", "generating", "review"])))
    }
    created = [start_draft(pid).id for pid in dict.fromkeys(body.person_ids) if pid not in busy]
    return {"created": created, "skipped": [pid for pid in body.person_ids if pid in busy]}


@router.get("/drafts")
def list_drafts(status: str | None = None, s: Session = Depends(get_session)) -> list[dict]:
    q = select(Draft).order_by(Draft.id.desc())
    if status:
        q = q.where(Draft.status.in_(status.split(",")))
    return [draft_row(s, d) for d in s.exec(q)]


@router.get("/drafts/{draft_id}")
def get_draft(draft_id: int, s: Session = Depends(get_session)) -> dict:
    d = s.get(Draft, draft_id)
    if not d:
        raise HTTPException(404)
    runs = s.exec(select(Run).where(Run.draft_id == d.id).order_by(Run.id)).all()
    return {
        **draft_row(s, d),
        "sentences": d.sentences,
        "hooks": d.hooks,
        "citations": citations(s, d.sentences),
        "runs": [
            {"id": r.id, "graph": r.graph, "status": r.status, "started_at": r.started_at} for r in runs
        ],
    }


@router.patch("/drafts/{draft_id}")
def edit(draft_id: int, body: DraftEdit, s: Session = Depends(get_session)) -> dict:
    d = s.get(Draft, draft_id)
    if d and d.status == "failed" and body.action == "discard":
        d.status = "discarded"
        s.add(d)
        s.commit()
        return {"id": draft_id, "status": d.status}
    if not d or d.status != "review":
        raise HTTPException(409, "only drafts in review can be edited")
    p = s.get(Person, d.person_id)
    d.subject, d.body, d.updated_at = body.subject, body.body, now()
    d.checks = {
        **d.checks,
        "issues": preflight.lint(body.subject, body.body, p.name),
        "edited": True,
        "words": len(preflight.words(body.body)),
    }
    d.checks["verdict"] = "needs_work" if d.checks["issues"] else d.checks.get("verdict", "ready")
    s.add(d)
    s.commit()
    return get_draft(draft_id, s)


@router.post("/drafts/{draft_id}/decision")
def decide(draft_id: int, body: Decision, s: Session = Depends(get_session)) -> dict:
    d = s.get(Draft, draft_id)
    if d and d.status == "failed" and body.action == "discard":
        d.status = "discarded"
        s.add(d)
        s.commit()
        return {"id": draft_id, "status": d.status}
    if not d or d.status != "review":
        raise HTTPException(409, f"draft is {d.status if d else 'missing'}, not awaiting review")
    d.status = (
        "sending" if body.action == "send" else ("generating" if body.action == "regenerate" else d.status)
    )
    s.add(d)
    s.commit()
    resume_draft(draft_id, body.model_dump())
    return {"id": draft_id, "status": d.status}


@router.get("/templates")
def templates(s: Session = Depends(get_session)) -> dict:
    return {t.kind: t.body for t in s.exec(select(Template))}


@router.put("/templates/{kind}")
def save_template(kind: str, body: TemplateIn, s: Session = Depends(get_session)) -> dict:
    if kind not in ("outreach", "follow_up", "thank_you"):
        raise HTTPException(404)
    row = s.get(Template, kind) or Template(kind=kind)
    row.body = body.body
    s.add(row)
    s.commit()
    return {"kind": kind, "body": row.body}
