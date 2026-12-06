import re

BANNED_PHRASES = [
    "i hope this email finds you well",
    "i hope this message finds you",
    "i am writing to",
    "i'm writing to",
    "i came across your profile",
    "passionate about",
    "synergy",
    "leverage",
    "delve",
    "thrilled",
    "esteemed",
    "kindly",
    "do the needful",
    "revert back",
    "game-changer",
    "game changer",
    "cutting-edge",
    "cutting edge",
    "in today's fast-paced",
    "fast-paced world",
    "i would be honored",
    "look forward to hearing from you soon",
    "rockstar",
    "ninja",
    "dear sir",
    "dear madam",
    "to whom it may concern",
    "humbly",
    "testament to",
    "i am reaching out to express",
    "unparalleled",
    "seamless",
    "revolutionize",
    "groundbreaking",
]

SPAM_WORDS = [
    "100% free",
    "for free",
    "free trial",
    "guarantee",
    "urgent",
    "act now",
    "risk-free",
    "winner",
    "click here",
    "$$$",
]

SENSITIVE = re.compile(
    r"\b(caste|religion|religious|hindu|muslim|christian|sikh|brahmin|dalit|married|wife|husband|"
    r"pregnan\w*|his age|her age|years old|gender|disabilit\w*)\b",
    re.I,
)

PLACEHOLDER = re.compile(r"\[[A-Z][^\]]{0,30}\]|\{\{.*?\}\}|<[A-Z_ ]+>|\bTODO\b|lorem ipsum", re.I)
NUMBER = re.compile(r"(?<![\w.])\d[\d,.]*(?!st\b|nd\b|rd\b|th\b)\s*(?:%|k\b|x\b|\+|lakh|crore)?", re.I)


def words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9'’]+", text)


def lint(subject: str, body: str, person_name: str = "") -> list[str]:
    issues: list[str] = []
    lowered = body.lower()
    n = len(words(body))
    if n > 140:
        issues.append(f"too long ({n} words; keep it under 130)")
    if n < 45:
        issues.append(f"too short ({n} words)")
    for phrase in BANNED_PHRASES:
        if phrase in lowered:
            issues.append(f"cliché: '{phrase}'")
    if PLACEHOLDER.search(body) or PLACEHOLDER.search(subject):
        issues.append("unfilled placeholder")
    if SENSITIVE.search(body):
        issues.append("mentions a sensitive personal attribute")
    if len(subject) > 70:
        issues.append("subject too long")
    if person_name:
        first = person_name.split()[0]
        greeting = body.strip().split("\n", 1)[0]
        names_in_greeting = re.findall(r"\b(?:Hi|Hey|Hello|Dear)\s+([A-Z][a-z]+)", greeting)
        if names_in_greeting and names_in_greeting[0].lower() != first.lower():
            issues.append(f"greets the wrong name ({names_in_greeting[0]})")
    if body.count("!") > 2:
        issues.append("too many exclamation marks")
    return issues


SCALE = {"k": 1e3, "lakh": 1e5, "crore": 1e7}


def number_values(text: str) -> list[tuple[str, float]]:
    out = []
    for m in NUMBER.finditer(text):
        raw = m.group(0).strip()
        digits = re.match(r"[\d,.]*\d", raw)
        if not digits:
            continue
        try:
            value = float(digits.group(0).replace(",", ""))
        except ValueError:
            continue
        suffix = raw[digits.end() :].strip().lower()
        out.append((raw, round(value * SCALE.get(suffix, 1), 4)))
    return out


def ungrounded_numbers(sentence: str, cited_texts: list[str]) -> list[str]:
    evidence = {v for _, v in number_values(" ".join(cited_texts))}
    return [raw for raw, value in number_values(sentence) if value not in evidence]


def readability(body: str) -> float:
    sentences = [s for s in re.split(r"[.!?]+\s", body) if s.strip()]
    w = words(body)
    if not sentences or not w:
        return 0.0
    return round(len(w) / len(sentences), 1)


def report(
    subject: str,
    body: str,
    hooks_used: int,
    grounded: bool,
    email_confidence: float | None,
    person_name: str = "",
) -> dict:
    issues = lint(subject, body, person_name)
    links = len(re.findall(r"https?://|\b[\w-]+\.(?:com|in|ai|io|app|dev|org)\b/?\S*", body))
    spam = [w for w in SPAM_WORDS if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", body, re.I)]
    checks = {
        "words": len(words(body)),
        "avg_sentence_words": readability(body),
        "links": links,
        "personal_hooks": hooks_used,
        "grounded": grounded,
        "spam_words": spam,
        "issues": issues,
        "email_confidence": email_confidence,
    }
    blockers = bool(issues) or not grounded or hooks_used == 0
    checks["verdict"] = "needs_work" if blockers else "ready"
    return checks
