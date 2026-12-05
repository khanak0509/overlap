import asyncio
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from app.config import Settings, get_settings

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "mailpit"}


class SendBlocked(RuntimeError):
    pass


@dataclass
class Envelope:
    to: str
    intended: str
    subject: str
    body: str


def resolve_recipient(intended: str, settings: Settings) -> str:
    if settings.send_mode == "sandbox":
        if settings.smtp_host not in LOCAL_HOSTS:
            raise SendBlocked("sandbox mode only delivers to a local SMTP sink (Mailpit)")
        return intended or "nobody@overlap.local"
    if settings.send_mode == "self":
        if not settings.self_email:
            raise SendBlocked("SELF_EMAIL is not configured")
        return settings.self_email
    raise SendBlocked(f"unknown send mode {settings.send_mode!r}")


def build_envelope(intended: str, subject: str, body: str, settings: Settings, who: str = "") -> Envelope:
    to = resolve_recipient(intended, settings)
    if settings.send_mode == "self":
        if to.lower() != settings.self_email.lower():
            raise SendBlocked("self mode may only deliver to SELF_EMAIL")
        target = " ".join(filter(None, [who, f"<{intended}>" if intended else "(no address found yet)"]))
        banner = f"[Overlap test send. Intended for: {target}. Not sent to them.]\n\n"
        return Envelope(to, intended, f"[TEST] {subject}", banner + body)
    return Envelope(to, intended, subject, body)


def _deliver(msg: EmailMessage, settings: Settings) -> None:
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as smtp:
        if settings.smtp_starttls:
            smtp.starttls()
        if settings.smtp_user and settings.smtp_password:
            smtp.login(settings.smtp_user, settings.smtp_password.replace(" ", ""))
        smtp.send_message(msg)


async def send(
    intended: str, subject: str, body: str, settings: Settings | None = None, who: str = ""
) -> dict:
    settings = settings or get_settings()
    env = build_envelope(intended, subject, body, settings, who)
    sender = settings.smtp_user or settings.self_email or "me@overlap.local"
    msg = EmailMessage()
    msg["From"] = formataddr((settings.sender_name or "Overlap", sender))
    msg["To"] = env.to
    msg["Subject"] = env.subject
    msg["Message-ID"] = make_msgid(domain="overlap.local")
    msg["X-Overlap-Intended"] = env.intended or ""
    msg.set_content(env.body)
    await asyncio.to_thread(_deliver, msg, settings)
    return {
        "message_id": msg["Message-ID"],
        "to": env.to,
        "intended": env.intended,
        "mode": settings.send_mode,
    }
