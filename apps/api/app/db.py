from collections.abc import Iterator
from typing import Any

from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine, select

from app.config import get_settings
from app.models import KV

_engine = None


def engine():
    global _engine
    if _engine is None:
        _engine = create_engine(
            f"sqlite:///{get_settings().db_path}", connect_args={"check_same_thread": False, "timeout": 30}
        )

        @event.listens_for(_engine, "connect")
        def _pragmas(conn, _):
            cur = conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

    return _engine


def use_engine(custom) -> None:
    global _engine
    _engine = custom


def init_db() -> None:
    SQLModel.metadata.create_all(engine())


def session() -> Session:
    return Session(engine(), expire_on_commit=False)


def get_session() -> Iterator[Session]:
    with session() as s:
        yield s


def kv_get(s: Session, key: str, default: dict | None = None) -> dict:
    row = s.exec(select(KV).where(KV.key == key)).first()
    return dict(row.value) if row else dict(default or {})


def kv_set(s: Session, key: str, value: dict[str, Any]) -> None:
    row = s.get(KV, key) or KV(key=key)
    row.value = value
    s.add(row)
    s.commit()
