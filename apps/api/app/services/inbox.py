import asyncio
import email
import imaplib
from datetime import timedelta

from sqlmodel import select

from app.config import Settings, get_settings
from app.db import session
from app.models import Draft, OutreachEvent, Person, now


def imap_configured(settings: Settings) -> bool:
    return bool(settings.imap_user and settings.imap_password)


def _fetch_reply_refs(settings: Settings, message_ids: list[str], since_days: int = 30) -> dict[str, dict]:
    found: dict[str, dict] = {}
    since = (now() - timedelta(days=since_days)).strftime("%d-%b-%Y")
    with imaplib.IMAP4_SSL(settings.imap_host) as box:
        box.login(settings.imap_user, settings.imap_password.replace(" ", ""))
        box.select("INBOX", readonly=True)
        for mid in message_ids:
            status, data = box.search(None, "SINCE", since, "HEADER", "In-Reply-To", mid)
            if status != "OK" or not data or not data[0]:
                status, data = box.search(None, "SINCE", since, "HEADER", "References", mid)
            if status == "OK" and data and data[0]:
                uid = data[0].split()[-1]
                _, msg_data = box.fetch(uid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
                headers = email.message_from_bytes(msg_data[0][1]) if msg_data and msg_data[0] else {}
                found[mid] = {
                    "from": headers.get("From", ""),
                    "subject": headers.get("Subject", ""),
                    "date": headers.get("Date", ""),
                }
    return found


async def sync_replies(settings: Settings | None = None) -> dict:
    settings = settings or get_settings()
    if settings.send_mode != "self" or not imap_configured(settings):
        return {"checked": 0, "new_replies": 0, "skipped": "IMAP not configured or not in self mode"}
    with session() as s:
        sent = list(s.exec(select(Draft).where(Draft.status == "sent", Draft.message_id != "")))
        replied = {e.draft_id for e in s.exec(select(OutreachEvent).where(OutreachEvent.type == "replied"))}
    pending = {d.message_id: d for d in sent if d.id not in replied}
    if not pending:
        return {"checked": 0, "new_replies": 0}
    found = await asyncio.to_thread(_fetch_reply_refs, settings, list(pending))
    with session() as s:
        for mid, meta in found.items():
            d = pending[mid]
            person = s.get(Person, d.person_id)
            person.stage, person.stage_at = "replied", now()
            s.add_all(
                [
                    person,
                    OutreachEvent(
                        person_id=person.id, draft_id=d.id, type="replied", meta={**meta, "detected": "imap"}
                    ),
                ]
            )
        s.commit()
    return {"checked": len(pending), "new_replies": len(found)}
