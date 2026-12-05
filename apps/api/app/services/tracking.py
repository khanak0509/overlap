from collections import Counter, defaultdict
from datetime import datetime, timedelta

from sqlmodel import Session, select

from app.config import get_settings
from app.db import kv_get
from app.models import Draft, OutreachEvent, Person, now

STAGES = ["drafted", "sent", "replied", "meeting", "closed"]


def clock(s: Session) -> datetime:
    return now() + timedelta(days=kv_get(s, "clock").get("offset_days", 0))


def due_follow_ups(s: Session) -> list[dict]:
    threshold = clock(s) - timedelta(days=get_settings().follow_up_days)
    events = list(s.exec(select(OutreachEvent).order_by(OutreachEvent.at)))
    last_sent: dict[int, OutreachEvent] = {}
    followed: set[int] = set()
    for e in events:
        if e.type in ("sent", "follow_up_sent"):
            last_sent[e.person_id] = e
    for d in s.exec(select(Draft).where(Draft.kind == "follow_up")):
        sent = last_sent.get(d.person_id)
        if sent and d.created_at >= sent.at and d.status not in ("discarded", "failed"):
            followed.add(d.person_id)
    out = []
    for person_id, event in last_sent.items():
        person = s.get(Person, person_id)
        if person.stage == "sent" and event.at <= threshold and person_id not in followed:
            out.append(
                {
                    "person_id": person_id,
                    "sent_at": event.at.isoformat(),
                    "days": (clock(s) - event.at).days,
                    "type": event.type,
                }
            )
    return out


def analytics(s: Session) -> dict:
    events = list(s.exec(select(OutreachEvent).order_by(OutreachEvent.at)))
    counts = Counter(e.type for e in events)
    sent_people = {e.person_id for e in events if e.type == "sent"}
    replied_people = {e.person_id for e in events if e.type == "replied"}
    first_sent: dict[int, datetime] = {}
    reply_hours = []
    for e in events:
        if e.type == "sent":
            first_sent.setdefault(e.person_id, e.at)
        if e.type == "replied" and e.person_id in first_sent:
            reply_hours.append((e.at - first_sent[e.person_id]).total_seconds() / 3600)
    series: dict[str, dict[str, int]] = defaultdict(lambda: {"sent": 0, "replied": 0, "drafted": 0})
    for e in events:
        if e.type in ("sent", "replied", "drafted"):
            series[e.at.date().isoformat()][e.type] += 1
    stage_counts = Counter(p.stage for p in s.exec(select(Person)))
    reply_hours.sort()
    return {
        "tiles": {
            "drafted": counts["drafted"],
            "sent": len(sent_people),
            "replied": len(replied_people),
            "reply_rate": round(len(replied_people) / len(sent_people), 3) if sent_people else 0,
            "median_reply_hours": round(reply_hours[len(reply_hours) // 2], 1) if reply_hours else None,
            "meetings": stage_counts["meeting"],
            "follow_ups_due": len(due_follow_ups(s)),
        },
        "series": [{"date": k, **v} for k, v in sorted(series.items())],
        "stages": {k: stage_counts.get(k, 0) for k in STAGES},
    }
