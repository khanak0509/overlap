import re
from functools import lru_cache

from rapidfuzz import fuzz

IIT_CAMPUSES = {
    "bombay": "bombay",
    "mumbai": "bombay",
    "b": "bombay",
    "delhi": "delhi",
    "d": "delhi",
    "madras": "madras",
    "chennai": "madras",
    "m": "madras",
    "kanpur": "kanpur",
    "k": "kanpur",
    "kharagpur": "kharagpur",
    "kgp": "kharagpur",
    "roorkee": "roorkee",
    "r": "roorkee",
    "guwahati": "guwahati",
    "g": "guwahati",
    "hyderabad": "hyderabad",
    "h": "hyderabad",
    "jodhpur": "jodhpur",
    "j": "jodhpur",
    "indore": "indore",
    "ropar": "ropar",
    "patna": "patna",
    "mandi": "mandi",
    "gandhinagar": "gandhinagar",
    "bhubaneswar": "bhubaneswar",
    "tirupati": "tirupati",
    "palakkad": "palakkad",
    "jammu": "jammu",
    "dharwad": "dharwad",
    "bhilai": "bhilai",
    "goa": "goa",
    "bhu": "bhu",
    "varanasi": "bhu",
    "ism": "dhanbad",
    "dhanbad": "dhanbad",
}

INSTITUTION_ALIASES = {
    "iisc": "iisc bangalore",
    "indian institute of science": "iisc bangalore",
    "bits": "bits pilani",
    "birla institute of technology and science": "bits pilani",
    "dtu": "delhi technological university",
    "delhi college of engineering": "delhi technological university",
    "nsut": "netaji subhas university of technology",
    "nsit": "netaji subhas university of technology",
    "iim a": "iim ahmedabad",
    "iima": "iim ahmedabad",
    "iim b": "iim bangalore",
    "iimb": "iim bangalore",
    "iim c": "iim calcutta",
    "iimc": "iim calcutta",
    "isb": "indian school of business",
    "vit": "vellore institute of technology",
    "manipal": "manipal institute of technology",
    "stanford": "stanford university",
    "mit": "massachusetts institute of technology",
    "cmu": "carnegie mellon university",
    "berkeley": "uc berkeley",
    "university of california berkeley": "uc berkeley",
}

COMPANY_SUFFIXES = re.compile(
    r"\b(private limited|pvt\.? ltd\.?|limited|ltd\.?|inc\.?|llc|corp(oration)?|technologies|technology|"
    r"solutions|software|india|labs?|co\.?|\(yc [a-z]\d+\))$"
)

COMPANY_ALIASES = {
    "google deepmind": "google",
    "deepmind": "google",
    "google india": "google",
    "amazon web services": "amazon",
    "aws": "amazon",
    "microsoft research": "microsoft",
    "msr": "microsoft",
    "flipkart internet": "flipkart",
    "ola cabs": "ola",
    "ani technologies": "ola",
    "zomato": "zomato",
    "eternal": "zomato",
    "phonepe": "phonepe",
    "paytm": "paytm",
    "one97 communications": "paytm",
    "meta": "meta",
    "facebook": "meta",
    "mckinsey & company": "mckinsey",
    "mckinsey and company": "mckinsey",
    "boston consulting group": "bcg",
    "goldman sachs": "goldman sachs",
    "jp morgan": "jpmorgan",
    "j.p. morgan": "jpmorgan",
    "jpmorgan chase": "jpmorgan",
    "afterquery": "afterquery",
}

CITY_ALIASES = {
    "bangalore": "bengaluru",
    "bengaluru": "bengaluru",
    "blr": "bengaluru",
    "gurgaon": "gurugram",
    "gurugram": "gurugram",
    "bombay": "mumbai",
    "mumbai": "mumbai",
    "navi mumbai": "mumbai",
    "new delhi": "delhi",
    "delhi": "delhi",
    "delhi ncr": "delhi",
    "ncr": "delhi",
    "noida": "noida",
    "greater noida": "noida",
    "madras": "chennai",
    "chennai": "chennai",
    "calcutta": "kolkata",
    "kolkata": "kolkata",
    "poona": "pune",
    "pune": "pune",
    "hyderabad": "hyderabad",
    "secunderabad": "hyderabad",
    "san francisco bay area": "san francisco",
    "sf": "san francisco",
    "palo alto": "san francisco",
}

CITY_STATE = {
    "bengaluru": "karnataka",
    "mysuru": "karnataka",
    "mangaluru": "karnataka",
    "gurugram": "haryana",
    "faridabad": "haryana",
    "mumbai": "maharashtra",
    "pune": "maharashtra",
    "nagpur": "maharashtra",
    "delhi": "delhi",
    "noida": "uttar pradesh",
    "lucknow": "uttar pradesh",
    "kanpur": "uttar pradesh",
    "varanasi": "uttar pradesh",
    "chennai": "tamil nadu",
    "coimbatore": "tamil nadu",
    "kolkata": "west bengal",
    "hyderabad": "telangana",
    "jaipur": "rajasthan",
    "jodhpur": "rajasthan",
    "udaipur": "rajasthan",
    "kota": "rajasthan",
    "dausa": "rajasthan",
    "ajmer": "rajasthan",
    "bikaner": "rajasthan",
    "alwar": "rajasthan",
    "sikar": "rajasthan",
    "pilani": "rajasthan",
    "ahmedabad": "gujarat",
    "surat": "gujarat",
    "vadodara": "gujarat",
    "indore": "madhya pradesh",
    "bhopal": "madhya pradesh",
    "patna": "bihar",
    "ranchi": "jharkhand",
    "bhubaneswar": "odisha",
    "kochi": "kerala",
    "thiruvananthapuram": "kerala",
    "chandigarh": "chandigarh",
    "guwahati": "assam",
    "dehradun": "uttarakhand",
}

ELITE_NETWORKS = {"iit": "IIT", "nit": "NIT", "iiit": "IIIT", "iim": "IIM", "bits pilani": "BITS"}


def _clean(text: str) -> str:
    text = text.lower().replace("&", " and ")
    text = re.sub(r"[^\w\s\-]", " ", text)
    text = text.replace("-", " ")
    return re.sub(r"\s+", " ", text).strip()


@lru_cache(maxsize=4096)
def institution(raw: str) -> str:
    text = _clean(raw)
    text = re.sub(r"^the ", "", text)
    text = (
        re.sub(
            r"\b(iit|nit|iiit|iim)\s+(?=\w)",
            lambda m: m.group(0) if not re.match(r"^(indian|national|international)", text) else "",
            text,
        )
        if "institute" in text
        else text
    )
    m = re.search(r"indian institute of technology\s*(\(?(?:indian school of mines|ism)\)?)?\s*(\w+)?", text)
    if m:
        campus = (m.group(2) or "").strip()
        if m.group(1):
            campus = "dhanbad"
        return f"iit {IIT_CAMPUSES.get(campus, campus)}".strip()
    m = re.match(r"^iit\s*(\w+)", text) or re.match(r"^iit(\w+)$", text)
    if m:
        campus = m.group(1)
        return f"iit {IIT_CAMPUSES.get(campus, campus)}"
    m = re.search(r"national institute of technology\s*,?\s*(\w+)?", text)
    if m:
        return f"nit {m.group(1) or ''}".strip()
    m = re.search(r"international institute of information technology\s*,?\s*(\w+)?", text)
    if m:
        return f"iiit {m.group(1) or ''}".strip()
    m = re.search(r"indian institute of management\s*,?\s*(\w+)?", text)
    if m:
        return f"iim {m.group(1) or ''}".strip()
    if "birla institute of technology and science" in text or re.match(r"^bits\b", text):
        return "bits pilani"
    for alias, canonical in INSTITUTION_ALIASES.items():
        if text == alias or text.startswith(alias + " "):
            return canonical
    return text


def institution_network(normalized: str) -> str | None:
    for prefix, label in ELITE_NETWORKS.items():
        if normalized == prefix or normalized.startswith(prefix + " "):
            return label
    return None


def pretty_institution(normalized: str) -> str:
    parts = normalized.split(" ", 1)
    if parts[0] in {"iit", "nit", "iiit", "iim", "iisc", "bits"}:
        return parts[0].upper() + (" " + parts[1].title() if len(parts) > 1 else "")
    return normalized.title()


@lru_cache(maxsize=4096)
def company(raw: str) -> str:
    text = _clean(raw)
    text = re.sub(r"\(.*?\)", "", text).strip()
    for _ in range(3):
        stripped = COMPANY_SUFFIXES.sub("", text).strip()
        if stripped == text or not stripped:
            break
        text = stripped
    return COMPANY_ALIASES.get(text, text)


@lru_cache(maxsize=2048)
def city(raw: str) -> str:
    text = _clean(raw.split(",")[0])
    return CITY_ALIASES.get(text, text)


def state_of(raw: str) -> str | None:
    lowered = raw.lower()
    for state in set(CITY_STATE.values()):
        if state in lowered:
            return state
    return CITY_STATE.get(city(raw))


def same(a: str, b: str, threshold: int = 92) -> bool:
    if not a or not b:
        return False
    return a == b or fuzz.token_sort_ratio(a, b) >= threshold


def tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9][a-z0-9+#.\-]*", text.lower()) if len(t) > 1}
