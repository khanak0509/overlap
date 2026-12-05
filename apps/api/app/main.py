import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from langchain_community.cache import SQLiteCache
from langchain_core.globals import set_llm_cache
from sqlmodel import select

from app.config import get_settings
from app.db import init_db, session
from app.models import Draft
from app.routers import drafts, lab, outreach, people, profile, runs
from app.runtime import runtime
from app.services import inbox

log = logging.getLogger("overlap")


async def poll_replies() -> None:
    settings = get_settings()
    while True:
        await asyncio.sleep(settings.reply_poll_seconds)
        with contextlib.suppress(Exception):
            await inbox.sync_replies(settings)


def recover_stuck_drafts() -> None:
    with session() as s:
        for d in s.exec(select(Draft).where(Draft.status.in_(["queued", "generating", "sending"]))):
            d.status, d.error = "failed", "interrupted by a server restart; regenerate it"
            s.add(d)
        s.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    recover_stuck_drafts()
    set_llm_cache(SQLiteCache(database_path=str(get_settings().llm_cache_path)))
    await runtime.start()
    poller = asyncio.create_task(poll_replies())
    yield
    poller.cancel()
    await runtime.stop()


app = FastAPI(title="Overlap API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
for r in (profile.router, people.router, drafts.router, runs.router, outreach.router, lab.router):
    app.include_router(r, prefix="/api")
