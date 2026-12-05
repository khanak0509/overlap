import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session, select
from sse_starlette.sse import EventSourceResponse

from app.db import get_session, session
from app.graphs.draft_email import GRAPH_SHAPE
from app.models import Draft, Person, Run
from app.runtime import runtime

router = APIRouter(tags=["runs"])


def run_summary(s: Session, r: Run) -> dict:
    d = s.get(Draft, r.draft_id) if r.draft_id else None
    p = s.get(Person, d.person_id) if d else None
    ends = [e for e in r.events if e["type"] == "node_end"]
    return {
        "id": r.id,
        "graph": r.graph,
        "status": r.status,
        "started_at": r.started_at,
        "finished_at": r.finished_at,
        "draft_id": r.draft_id,
        "person": p.name if p else None,
        "nodes": len(ends),
        "ms": sum(e.get("ms", 0) for e in ends),
        "retries": max(0, sum(1 for e in ends if e["node"] == "write") - 1),
    }


@router.get("/graph/shape")
def shape() -> dict:
    return GRAPH_SHAPE


@router.get("/runs")
def list_runs(limit: int = 50, s: Session = Depends(get_session)) -> list[dict]:
    return [run_summary(s, r) for r in s.exec(select(Run).order_by(Run.id.desc()).limit(limit))]


@router.get("/runs/{run_id}")
def get_run(run_id: int, s: Session = Depends(get_session)) -> dict:
    r = s.get(Run, run_id)
    if not r:
        raise HTTPException(404)
    return {**run_summary(s, r), "events": r.events}


async def _stream(request: Request, run_id: int | None):
    q = runtime.hub.subscribe(run_id)
    try:
        if run_id is not None:
            with session() as s:
                r = s.get(Run, run_id)
                past = list(r.events) if r else []
            for e in past:
                yield {"event": "run", "data": json.dumps({"run_id": run_id, **e}, default=str)}
            if past and past[-1]["type"] in ("run_end", "run_error", "interrupt"):
                return
        while not await request.is_disconnected():
            try:
                event = await asyncio.wait_for(q.get(), timeout=15)
            except TimeoutError:
                yield {"event": "ping", "data": "{}"}
                continue
            yield {"event": "run", "data": json.dumps(event, default=str)}
            if run_id is not None and event["type"] in ("run_end", "run_error", "interrupt"):
                return
    finally:
        runtime.hub.unsubscribe(run_id, q)


@router.get("/runs/{run_id}/stream")
async def stream_run(run_id: int, request: Request):
    return EventSourceResponse(_stream(request, run_id))


@router.get("/stream")
async def stream_all(request: Request):
    return EventSourceResponse(_stream(request, None))
