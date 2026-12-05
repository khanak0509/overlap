from collections import Counter
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session, select

from app.config import get_settings
from app.db import get_session, kv_get
from app.models import Company, EmailCandidate, Fact, Person
from app.runtime import runtime
from app.services import email_pipeline, inbox

router = APIRouter(tags=["lab"])


class EmailRunIn(BaseModel):
    person_ids: list[int] | None = None
    limit: int = 30
    probe: bool = False


@router.get("/lab/data")
def data_stats(s: Session = Depends(get_session)) -> dict:
    companies = list(s.exec(select(Company)))
    people = list(s.exec(select(Person)))
    facts = list(s.exec(select(Fact)))
    kinds_by_person: dict[int, set] = {}
    for f in facts:
        if f.subject_type == "person":
            kinds_by_person.setdefault(f.subject_id, set()).add(f.kind)
    n = len(people) or 1

    def coverage(kind: str) -> float:
        return round(sum(1 for p in people if kind in kinds_by_person.get(p.id, set())) / n, 3)

    domains = Counter(urlparse(u).netloc.removeprefix("www.") for f in facts if (u := f.source_url))
    return {
        "companies": len(companies),
        "people": len(people),
        "facts": len(facts),
        "coverage": {k: coverage(k) for k in ("education", "past_company", "location", "bio", "hometown")},
        "with_public_email": sum(1 for p in people if p.public_email),
        "with_github": sum(1 for c in companies if c.github_org),
        "hiring": sum(1 for c in companies if c.hiring_signal),
        "sectors": Counter(c.sector for c in companies).most_common(12),
        "stages": Counter(c.stage for c in companies).most_common(),
        "cities": Counter(c.city for c in companies).most_common(10),
        "top_sources": domains.most_common(15),
        "build": kv_get(s, "build_report"),
    }


@router.get("/lab/emails")
def email_results(s: Session = Depends(get_session)) -> dict:
    people = {p.id: p for p in s.exec(select(Person))}
    companies = {c.id: c for c in s.exec(select(Company))}
    rows: dict[int, dict] = {}
    for e in s.exec(
        select(EmailCandidate).order_by(EmailCandidate.person_id, EmailCandidate.confidence.desc())
    ):
        p = people[e.person_id]
        row = rows.setdefault(
            p.id,
            {
                "person_id": p.id,
                "name": p.name,
                "company": companies[p.company_id].name,
                "domain": companies[p.company_id].domain,
                "best": None,
                "candidates": [],
            },
        )
        item = e.model_dump(exclude={"person_id"})
        row["candidates"].append(item)
        if e.is_best:
            row["best"] = item
    return {"summary": kv_get(s, "email_run"), "rows": list(rows.values())}


@router.post("/lab/emails/run")
async def run_emails(body: EmailRunIn, s: Session = Depends(get_session)) -> dict:
    ids = body.person_ids
    if not ids:
        ids = [p.id for p in s.exec(select(Person).order_by(Person.id))][: body.limit]
    runtime.spawn(email_pipeline.run(ids, body.probe))
    return {"queued": len(ids)}


@router.get("/health")
async def health() -> dict:
    st = get_settings()
    models: list[str] = []
    ollama_ok = False
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            r = await client.get(f"{st.ollama_base_url}/api/tags")
            models = [m["name"] for m in r.json().get("models", [])]
            ollama_ok = True
    except Exception:
        pass

    def has(name: str) -> bool:
        return any(
            m == name or m == f"{name}:latest" or m.startswith(name + ":") and ":" not in name for m in models
        )

    return {
        "ok": True,
        "ollama": {
            "reachable": ollama_ok,
            "models": models,
            "required": {m: has(m) for m in (st.gen_model, st.judge_model, st.embed_model)},
        },
        "send_mode": st.send_mode,
        "self_email_set": bool(st.self_email),
        "smtp": {"host": st.smtp_host, "auth": bool(st.smtp_user and st.smtp_password)},
        "imap": inbox.imap_configured(st),
        "models": {"gen": st.gen_model, "judge": st.judge_model, "embed": st.embed_model},
    }
