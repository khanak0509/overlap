from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


def now() -> datetime:
    return datetime.now(UTC)


def json_field(default: Any = None) -> Any:
    factory = (lambda: list(default)) if isinstance(default, list) else (lambda: dict(default or {}))
    return Field(default_factory=factory, sa_column=Column(JSON))


class Profile(SQLModel, table=True):
    id: int | None = Field(default=1, primary_key=True)
    name: str = ""
    email: str = ""
    headline: str = ""
    raw_text: str = ""
    answers: dict = json_field({})
    preferences: dict = json_field({})
    updated_at: datetime = Field(default_factory=now)


class UserFact(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    kind: str = Field(index=True)
    value: str
    normalized: str = ""
    detail: str = ""
    source: str = "cv"
    confidence: float = 1.0


class Company(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    slug: str = Field(index=True, unique=True)
    name: str
    website: str = ""
    domain: str = Field(default="", index=True)
    city: str = ""
    sector: str = ""
    tags: list = json_field([])
    stage: str = "unknown"
    founded_year: int | None = None
    headcount_band: str = "unknown"
    yc_batch: str | None = None
    description: str = ""
    hiring_signal: str | None = None
    github_org: str | None = None
    github: dict = json_field({})
    why_work_here: str = ""
    rubric: dict = json_field({})
    sources: list = json_field([])


class Person(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    company_id: int = Field(foreign_key="company.id", index=True)
    name: str
    role: str = ""
    location: str | None = None
    hometown: str | None = None
    bio: str = ""
    links: dict = json_field({})
    public_email: str | None = None
    is_founder: bool = True
    sources: list = json_field([])
    stage: str = Field(default="new", index=True)
    stage_at: datetime | None = None


class Fact(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    subject_type: str = Field(index=True)
    subject_id: int = Field(index=True)
    kind: str = Field(index=True)
    value: str
    normalized: str = ""
    detail: str = ""
    source_url: str = ""
    retrieved_at: datetime = Field(default_factory=now)


class EmailCandidate(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    person_id: int = Field(foreign_key="person.id", index=True)
    address: str
    pattern: str
    prior: float = 0.0
    evidence: str = ""
    mx_ok: bool | None = None
    provider: str = ""
    smtp_result: str = "not_probed"
    catch_all: bool | None = None
    status: str = "unknown"
    confidence: float = 0.0
    reason: str = ""
    is_best: bool = False
    checked_at: datetime = Field(default_factory=now)


class Draft(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    person_id: int = Field(foreign_key="person.id", index=True)
    kind: str = "outreach"
    subject: str = ""
    body: str = ""
    sentences: list = json_field([])
    hooks: dict = json_field({})
    checks: dict = json_field({})
    proof_of_work: str = ""
    status: str = Field(default="queued", index=True)
    error: str = ""
    revision: int = 0
    thread_id: str = ""
    message_id: str = ""
    to_address: str = ""
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class OutreachEvent(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    person_id: int = Field(foreign_key="person.id", index=True)
    draft_id: int | None = Field(default=None, foreign_key="draft.id")
    type: str = Field(index=True)
    at: datetime = Field(default_factory=now, index=True)
    meta: dict = json_field({})


class Template(SQLModel, table=True):
    kind: str = Field(primary_key=True)
    body: str = ""


class Run(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    graph: str
    thread_id: str = Field(index=True)
    draft_id: int | None = Field(default=None, index=True)
    status: str = "running"
    started_at: datetime = Field(default_factory=now)
    finished_at: datetime | None = None
    events: list = json_field([])


class Embedding(SQLModel, table=True):
    key: str = Field(primary_key=True)
    model: str
    text_hash: str
    vector: list = json_field([])


class KV(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: dict = json_field({})
