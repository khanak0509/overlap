import re
import unicodedata
from dataclasses import dataclass

HONORIFICS = {"dr", "mr", "mrs", "ms", "prof", "shri", "smt", "er", "ca"}

PATTERN_PRIORS = {
    "first": 0.42,
    "first.last": 0.22,
    "firstlast": 0.09,
    "f.last": 0.05,
    "flast": 0.06,
    "first_last": 0.02,
    "firstl": 0.03,
    "last": 0.02,
    "first.l": 0.02,
    "last.first": 0.01,
}

ROLE_ACCOUNTS = {
    "info",
    "hello",
    "contact",
    "support",
    "careers",
    "jobs",
    "hr",
    "sales",
    "team",
    "admin",
    "founders",
    "press",
    "media",
    "hi",
    "help",
    "partnerships",
    "privacy",
    "legal",
    "security",
}


@dataclass
class NameParts:
    first: str
    last: str
    middle: list[str]


@dataclass
class Candidate:
    address: str
    pattern: str
    prior: float


def ascii_slug(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", text.lower())


def split_name(full_name: str) -> NameParts:
    raw = re.sub(r"\(.*?\)", " ", full_name)
    parts = [p for p in re.split(r"[\s\-]+", raw) if p]
    parts = [p for p in parts if ascii_slug(p) not in HONORIFICS]
    cleaned = [ascii_slug(p) for p in parts]
    cleaned = [c for c in cleaned if c]
    if not cleaned:
        return NameParts("", "", [])
    if len(cleaned) == 1:
        return NameParts(cleaned[0], "", [])
    first = cleaned[0]
    if len(first) == 1 and len(cleaned) > 2:
        first = cleaned[1]
        return NameParts(first, cleaned[-1], [cleaned[0]] + cleaned[2:-1])
    return NameParts(first, cleaned[-1], cleaned[1:-1])


def render(pattern: str, name: NameParts) -> str | None:
    f, ln = name.first, name.last
    if not f or (not ln and pattern != "first"):
        return None
    table = {
        "first": f,
        "first.last": f"{f}.{ln}",
        "firstlast": f"{f}{ln}",
        "f.last": f"{f[0]}.{ln}",
        "flast": f"{f[0]}{ln}",
        "first_last": f"{f}_{ln}",
        "firstl": f"{f}{ln[0]}" if ln else None,
        "last": ln,
        "first.l": f"{f}.{ln[0]}" if ln else None,
        "last.first": f"{ln}.{f}",
    }
    return table.get(pattern)


def detect_pattern(address: str, name: NameParts) -> str | None:
    local = address.split("@")[0].lower()
    for pattern in PATTERN_PRIORS:
        if render(pattern, name) == local:
            return pattern
    return None


def learned_priors(known: list[tuple[str, NameParts]]) -> dict[str, float]:
    priors = dict(PATTERN_PRIORS)
    hits = [p for addr, name in known if (p := detect_pattern(addr, name))]
    for pattern in hits:
        priors[pattern] = priors.get(pattern, 0) + 2.0
    total = sum(priors.values())
    return {k: v / total for k, v in priors.items()}


def candidates(full_name: str, domain: str, priors: dict[str, float] | None = None) -> list[Candidate]:
    name = split_name(full_name)
    priors = priors or PATTERN_PRIORS
    seen: set[str] = set()
    out: list[Candidate] = []
    for pattern, prior in sorted(priors.items(), key=lambda kv: -kv[1]):
        local = render(pattern, name)
        if not local or local in seen:
            continue
        seen.add(local)
        out.append(Candidate(f"{local}@{domain.lower()}", pattern, round(prior, 3)))
    return out


def is_role_account(address: str) -> bool:
    return address.split("@")[0].lower() in ROLE_ACCOUNTS


def mask(address: str) -> str:
    if "@" not in address:
        return address
    local, domain = address.split("@", 1)
    return f"{local[0]}{'*' * max(3, len(local) - 1)}@{domain}"
