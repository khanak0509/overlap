import asyncio
import random
import re
import smtplib
import string
from dataclasses import dataclass, field

import dns.asyncresolver
import dns.exception
import dns.resolver

SYNTAX = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$", re.I)
DISPOSABLE = {"mailinator.com", "guerrillamail.com", "10minutemail.com", "tempmail.com", "yopmail.com"}

PROVIDERS = [
    ("google", ("google.com", "googlemail.com")),
    ("microsoft", ("outlook.com", "protection.outlook.com")),
    ("zoho", ("zoho.com", "zoho.in", "zohomail.com")),
    ("proton", ("protonmail.ch",)),
    ("amazon-ses", ("amazonses.com", "amazonaws.com")),
    ("mimecast", ("mimecast.com",)),
]


@dataclass
class DomainReport:
    domain: str
    mx: list[str] = field(default_factory=list)
    provider: str = "unknown"
    catch_all: bool | None = None
    error: str = ""


@dataclass
class Verdict:
    address: str
    status: str
    confidence: float
    smtp_result: str
    reason: str


def provider_from_mx(hosts: list[str]) -> str:
    for name, suffixes in PROVIDERS:
        if any(h.rstrip(".").lower().endswith(suffixes) for h in hosts):
            return name
    return "self-hosted/other" if hosts else "none"


async def lookup_mx(domain: str, attempts: int = 3) -> DomainReport:
    report = DomainReport(domain)
    for attempt in range(attempts):
        try:
            answers = await dns.asyncresolver.resolve(domain, "MX", lifetime=10)
            report.mx = [str(r.exchange).rstrip(".") for r in sorted(answers, key=lambda r: r.preference)]
            report.error = ""
            break
        except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN) as exc:
            report.error = type(exc).__name__
            break
        except dns.exception.DNSException as exc:
            report.error = f"dns:{type(exc).__name__}"
            await asyncio.sleep(1 + attempt)
    report.provider = provider_from_mx(report.mx) if not report.error.startswith("dns:") else "lookup_failed"
    return report


def _rcpt(mx_host: str, address: str, helo: str, timeout: int = 10) -> int:
    with smtplib.SMTP(mx_host, 25, timeout=timeout) as smtp:
        smtp.ehlo(helo)
        smtp.mail(f"probe@{helo}")
        code, _ = smtp.rcpt(address)
        return code


async def smtp_probe(report: DomainReport, address: str, helo: str = "overlap.local") -> str:
    if not report.mx:
        return "no_mx"
    try:
        code = await asyncio.to_thread(_rcpt, report.mx[0], address, helo)
    except (TimeoutError, ConnectionRefusedError, OSError):
        return "port25_blocked"
    except smtplib.SMTPException as exc:
        return f"smtp_error:{type(exc).__name__}"
    if code in (250, 251):
        return "accepted"
    if code in (450, 451, 452):
        return "greylisted"
    return "rejected"


async def detect_catch_all(report: DomainReport) -> bool | None:
    junk = "".join(random.choices(string.ascii_lowercase, k=14))
    result = await smtp_probe(report, f"{junk}@{report.domain}")
    if result == "accepted":
        return True
    if result == "rejected":
        return False
    return None


def verdict(address: str, report: DomainReport, prior: float, smtp_result: str, evidence: str) -> Verdict:
    if not SYNTAX.match(address):
        return Verdict(address, "invalid", 0.0, smtp_result, "bad syntax")
    domain = address.split("@")[1].lower()
    if domain in DISPOSABLE:
        return Verdict(address, "invalid", 0.0, smtp_result, "disposable domain")
    if report.error.startswith("dns:"):
        return Verdict(
            address,
            "unknown",
            round(0.1 + prior * 0.5, 2),
            smtp_result,
            f"DNS lookup failed ({report.error}); retry later",
        )
    if not report.mx:
        return Verdict(address, "invalid", 0.02, smtp_result, f"domain has no MX ({report.error or 'none'})")
    if evidence == "published":
        return Verdict(
            address, "valid", 0.97, smtp_result, "published by the person/company on their own site"
        )
    if smtp_result == "rejected":
        return Verdict(address, "invalid", 0.03, smtp_result, "mail server rejected RCPT")
    if smtp_result == "accepted" and report.catch_all is False:
        return Verdict(
            address, "valid", 0.93, smtp_result, "mail server accepted RCPT; domain is not catch-all"
        )
    if evidence == "domain_pattern":
        conf = min(0.85, 0.55 + prior)
        return Verdict(
            address,
            "risky",
            round(conf, 2),
            smtp_result,
            "matches the pattern of a published address at this domain",
        )
    if report.catch_all:
        return Verdict(
            address,
            "risky",
            round(min(0.6, 0.25 + prior), 2),
            smtp_result,
            f"catch-all domain ({report.provider}); pattern prior {prior:.0%}",
        )
    base = 0.2 + prior * 0.9
    note = "SMTP not probed" if smtp_result == "not_probed" else f"SMTP {smtp_result}"
    return Verdict(
        address,
        "unknown",
        round(min(base, 0.6), 2),
        smtp_result,
        f"MX ok ({report.provider}); {note}; pattern prior {prior:.0%}",
    )
