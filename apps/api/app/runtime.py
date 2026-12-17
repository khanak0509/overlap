import asyncio
import contextlib
import json
import time
import uuid
from collections import defaultdict
from typing import Any

import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from app.config import get_settings
from app.db import session
from app.graphs import draft_email
from app.models import Draft, OutreachEvent, Run, now

MODEL_FREE = {"send", "discard"}


class Hub:
    def __init__(self) -> None:
        self.subscribers: dict[int, list[asyncio.Queue]] = defaultdict(list)
        self.global_subscribers: list[asyncio.Queue] = []

    def subscribe(self, run_id: int | None) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=500)
        (self.subscribers[run_id] if run_id is not None else self.global_subscribers).append(q)
        return q

    def unsubscribe(self, run_id: int | None, q: asyncio.Queue) -> None:
        bucket = self.subscribers[run_id] if run_id is not None else self.global_subscribers
        if q in bucket:
            bucket.remove(q)

    def publish(self, run_id: int, event: dict) -> None:
        for q in [*self.subscribers.get(run_id, []), *self.global_subscribers]:
            if not q.full():
                q.put_nowait({"run_id": run_id, **event})


class Runtime:
    def __init__(self) -> None:
        self.hub = Hub()
        self.conn: aiosqlite.Connection | None = None
        self.draft_graph = None
        self.semaphore = asyncio.Semaphore(get_settings().ollama_parallel)
        self.tasks: set[asyncio.Task] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    async def start(self, checkpointer=None) -> None:
        self.loop = asyncio.get_running_loop()
        if checkpointer is None:
            self.conn = await aiosqlite.connect(get_settings().checkpoint_path)
            checkpointer = AsyncSqliteSaver(self.conn)
            await checkpointer.setup()
        self.draft_graph = draft_email.build(checkpointer)

    async def stop(self) -> None:
        for task in list(self.tasks):
            task.cancel()
        if self.conn:
            await self.conn.close()

    def spawn(self, coro) -> None:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            self.loop.call_soon_threadsafe(self._track, coro)
        else:
            self._track(coro)

    def _track(self, coro) -> None:
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)


runtime = Runtime()


def _brief(value: Any, limit: int = 1200) -> Any:
    try:
        text = json.dumps(value, default=str)
    except TypeError:
        text = str(value)
    if len(text) <= limit:
        return json.loads(text) if text.startswith(("{", "[")) else text
    return text[:limit] + "…"


def _record(run_id: int, event: dict) -> None:
    with session() as s:
        run = s.get(Run, run_id)
        run.events = [*run.events, event]
        if event["type"] in ("run_end", "run_error", "interrupt"):
            run.status = {"run_end": "done", "run_error": "failed", "interrupt": "waiting"}[event["type"]]
            run.finished_at = now()
        elif event["type"] == "run_start":
            run.status = "running"
        s.add(run)
        s.commit()
    runtime.hub.publish(run_id, event)


def new_run(graph: str, thread_id: str, draft_id: int | None) -> int:
    with session() as s:
        run = Run(graph=graph, thread_id=thread_id, draft_id=draft_id)
        s.add(run)
        s.commit()
        return run.id


async def execute_draft(draft_id: int, payload: Any, label: str = "draft") -> int:
    with session() as s:
        draft = s.get(Draft, draft_id)
        thread_id = draft.thread_id
    run_id = new_run(label, thread_id, draft_id)
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 40}
    gate = contextlib.nullcontext() if label in MODEL_FREE else runtime.semaphore
    async with gate:
        started: dict[str, float] = {}
        _record(run_id, {"type": "run_start", "ts": time.time(), "label": label})
        try:
            async for chunk in runtime.draft_graph.astream(payload, config, stream_mode="tasks"):
                name = chunk.get("name")
                if name is None or name.startswith("__"):
                    continue
                if "input" in chunk and "result" not in chunk and "error" not in chunk:
                    started[chunk["id"]] = time.time()
                    _record(
                        run_id, {"type": "node_start", "node": name, "ts": time.time(), "task": chunk["id"]}
                    )
                else:
                    t0 = started.pop(chunk["id"], time.time())
                    interrupts = chunk.get("interrupts") or []
                    status = "error" if chunk.get("error") else ("interrupt" if interrupts else "done")
                    _record(
                        run_id,
                        {
                            "type": "node_end",
                            "node": name,
                            "ts": time.time(),
                            "task": chunk["id"],
                            "status": status,
                            "ms": int((time.time() - t0) * 1000),
                            "output": _brief(chunk.get("result")) if status == "done" else None,
                            "error": str(chunk.get("error")) if chunk.get("error") else None,
                        },
                    )
            snapshot = await runtime.draft_graph.aget_state(config)
            if snapshot.next:
                _record(run_id, {"type": "interrupt", "ts": time.time(), "waiting_on": list(snapshot.next)})
            else:
                _record(run_id, {"type": "run_end", "ts": time.time()})
        except Exception as exc:
            with session() as s:
                d = s.get(Draft, draft_id)
                if d.status not in ("sent",):
                    d.status, d.error = "failed", f"{type(exc).__name__}: {exc}"[:500]
                    s.add(d)
                    s.commit()
            _record(
                run_id,
                {"type": "run_error", "ts": time.time(), "error": f"{type(exc).__name__}: {exc}"[:500]},
            )
    return run_id


def create_draft(person_id: int, kind: str = "outreach") -> Draft:
    with session() as s:
        draft = Draft(
            person_id=person_id, kind=kind, status="queued", thread_id=f"draft-{uuid.uuid4().hex[:12]}"
        )
        s.add(draft)
        s.commit()
        if kind == "outreach":
            s.add(OutreachEvent(person_id=person_id, draft_id=draft.id, type="drafted"))
            from app.models import Person

            person = s.get(Person, person_id)
            if person.stage == "new":
                person.stage, person.stage_at = "drafted", now()
                s.add(person)
            s.commit()
        return draft


def start_draft(person_id: int, kind: str = "outreach", instruction: str = "") -> Draft:
    draft = create_draft(person_id, kind)
    runtime.spawn(
        execute_draft(
            draft.id, {"draft_id": draft.id, "person_id": person_id, "kind": kind, "instruction": instruction}
        )
    )
    return draft


def resume_draft(draft_id: int, decision: dict) -> None:
    label = "send" if decision.get("action") == "send" else decision.get("action", "resume")
    runtime.spawn(execute_draft(draft_id, Command(resume=decision), label))
