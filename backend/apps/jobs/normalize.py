"""Pure helpers that turn raw job-board fields into comparable values.

Nothing here touches the database or the network, so every rule is covered by table tests.
Unknown is a valid answer: a location or category that can't be read with confidence is left
empty rather than guessed.
"""

from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass

# --------------------------------------------------------------------------------------------
# Locations
# --------------------------------------------------------------------------------------------
PROVINCES: dict[str, str] = {
    "AB": "Alberta", "BC": "British Columbia", "MB": "Manitoba", "NB": "New Brunswick",
    "NL": "Newfoundland and Labrador", "NS": "Nova Scotia", "NT": "Northwest Territories", "NU": "Nunavut",
    "ON": "Ontario", "PE": "Prince Edward Island", "QC": "Quebec", "SK": "Saskatchewan", "YT": "Yukon",
}  # fmt: skip
STATES: dict[str, str] = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado",
    "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}  # fmt: skip
_PROVINCE_BY_NAME = {name.lower(): code for code, name in PROVINCES.items()} | {
    "québec": "QC",
    "newfoundland": "NL",
    "pei": "PE",
}
_STATE_BY_NAME = {name.lower(): code for code, name in STATES.items()}

# Cities often written without a province or state
_CITIES: dict[str, tuple[str, str, str]] = {
    "toronto": ("Toronto", "ON", "CA"), "mississauga": ("Mississauga", "ON", "CA"),
    "markham": ("Markham", "ON", "CA"), "ottawa": ("Ottawa", "ON", "CA"), "waterloo": ("Waterloo", "ON", "CA"),
    "kitchener": ("Kitchener", "ON", "CA"), "hamilton": ("Hamilton", "ON", "CA"), "london": ("", "", ""),
    "vancouver": ("Vancouver", "BC", "CA"), "burnaby": ("Burnaby", "BC", "CA"), "victoria": ("Victoria", "BC", "CA"),
    "montreal": ("Montreal", "QC", "CA"), "montréal": ("Montreal", "QC", "CA"),
    "quebec city": ("Quebec City", "QC", "CA"), "calgary": ("Calgary", "AB", "CA"),
    "edmonton": ("Edmonton", "AB", "CA"), "winnipeg": ("Winnipeg", "MB", "CA"), "halifax": ("Halifax", "NS", "CA"),
    "regina": ("Regina", "SK", "CA"), "saskatoon": ("Saskatoon", "SK", "CA"),
    "new york": ("New York", "NY", "US"), "new york city": ("New York", "NY", "US"), "nyc": ("New York", "NY", "US"),
    "san francisco": ("San Francisco", "CA", "US"), "seattle": ("Seattle", "WA", "US"),
    "boston": ("Boston", "MA", "US"), "chicago": ("Chicago", "IL", "US"), "austin": ("Austin", "TX", "US"),
    "los angeles": ("Los Angeles", "CA", "US"), "denver": ("Denver", "CO", "US"),
    "atlanta": ("Atlanta", "GA", "US"), "washington, dc": ("Washington", "DC", "US"),
    "san jose": ("San Jose", "CA", "US"), "santa clara": ("Santa Clara", "CA", "US"),
    "mountain view": ("Mountain View", "CA", "US"), "palo alto": ("Palo Alto", "CA", "US"),
}  # fmt: skip
_CANADA = {"canada", "ca-can", "can"}
_USA = {"united states", "united states of america", "usa", "us", "u.s.", "u.s.a.", "america"}
_SPLIT = re.compile(r"\s*[;|/]\s*|\s+or\s+")
_PARTS = re.compile(r"\s*,\s*|\s+-\s+|\s*\(\s*|\s*\)\s*")
_MANY = re.compile(r"^\d+\s+locations?$|^multiple locations?$|^various locations?$", re.I)


@dataclass(frozen=True)
class Location:
    city: str = ""
    province: str = ""  # two-letter province (CA) or state (US) code
    country: str = ""  # "CA", "US" or "" when unknown / elsewhere
    remote: str = "unknown"  # onsite | hybrid | remote | unknown


def _remote_mode(text: str, hint: str = "") -> str:
    probe = f"{text} {hint}".lower()
    if "hybrid" in probe:
        return "hybrid"
    if "remote" in probe or "work from home" in probe or "telework" in probe:
        return "remote"
    if hint.lower() in {"onsite", "on-site", "in office", "inoffice"}:
        return "onsite"
    return "unknown"


def _parse_one(text: str) -> Location:
    raw = text.strip().strip(".")
    if not raw or _MANY.match(raw):
        return Location()
    low = raw.lower()
    if low in _CITIES:
        city, prov, country = _CITIES[low]
        return Location(city, prov, country)
    parts = [
        p.strip() for p in _PARTS.split(raw) if p and p.strip().lower() not in {"remote", "hybrid", "on-site", "onsite"}
    ]
    # Pass 1: country words. Pass 2: province / state codes and names. Pass 3: the city.
    country = province = city = ""
    rest: list[str] = []
    for token in parts:
        lp = token.lower()
        if lp in _CANADA:
            country = "CA"
        elif lp in _USA:
            country = "US"
        else:
            rest.append(token)
    # Two-letter codes first ("New York, NY": NY is the state, New York the city), then full names
    after_codes: list[str] = []
    for token in rest:
        code = token.upper() if len(token) == 2 and token.isalpha() else ""
        # A two-letter code after a city is a province or a state; "CA" there means California
        if code in PROVINCES and country in ("", "CA") and not province:
            province, country = code, "CA"
        elif code in STATES and country in ("", "US") and not province:
            province, country = code, "US"
        else:
            after_codes.append(token)
    remaining: list[str] = []
    for token in after_codes:
        lp = token.lower()
        if lp in _PROVINCE_BY_NAME and country in ("", "CA") and not province:
            province, country = _PROVINCE_BY_NAME[lp], "CA"
        elif lp in _STATE_BY_NAME and country in ("", "US") and not province and lp not in _CITIES:
            province, country = _STATE_BY_NAME[lp], "US"
        else:
            remaining.append(token)
    for token in remaining:
        lp = token.lower()
        if lp in _CITIES and _CITIES[lp][2] and country in ("", _CITIES[lp][2]):
            c_city, c_prov, c_country = _CITIES[lp]
            city, province, country = c_city, province or c_prov, c_country
            break
        if not any(ch.isdigit() for ch in token) and len(token) > 1:
            city = token.title() if token.isupper() and len(token) > 3 else token
            break
    if not country:
        return Location()  # a city alone, in an unknown country: don't guess
    return Location(city, province, country)


def parse_location(raw: str, remote_hint: str = "") -> Location:
    """Best Canadian or US reading of a job-board location string; empty fields when unsure.

    Multi-location strings ("Toronto, ON; Remote - US") resolve to the first Canadian or US
    entry. The remote mode looks at the whole string plus the board's own hint.
    """
    text = (raw or "").strip()
    mode = _remote_mode(text, remote_hint)
    candidates = [c for c in _SPLIT.split(text) if c] or [text]
    best = Location()
    for cand in candidates:
        loc = _parse_one(cand)
        if loc.country:
            best = loc
            break
    if best.city and mode == "unknown":
        mode = "onsite"
    return Location(best.city, best.province, best.country, mode)


# --------------------------------------------------------------------------------------------
# Categories
# --------------------------------------------------------------------------------------------
CATEGORIES = ("it", "engineering", "business", "admin", "other")

_RULES: list[tuple[str, re.Pattern[str]]] = [
    # Engineer titles that are really sales roles come first
    ("business", re.compile(r"\b(sales|solutions?|pre-?sales|customer success|field sales) engineer", re.I)),
    (
        "it",
        re.compile(
            r"\b(software|developer|programmer|front[- ]?end|back[- ]?end|full[- ]?stack|web|mobile|ios|android"
            r"|devops|dev ops|site reliability|sre|cloud|platform engineer|infrastructure engineer|data engineer"
            r"|data scientist|data analyst|analytics engineer|machine learning|\bml\b|\bai\b|deep learning|llm"
            r"|security engineer|cyber ?security|infosec|application security|penetration|qa\b|quality assurance"
            r"|test automation|sdet|it support|help ?desk|service desk|systems? administrator|sysadmin"
            r"|network (engineer|administrator)|database|dba\b|engineering manager|ux|ui designer|product designer"
            r"|technical support|tech support|solutions architect|enterprise architect|it (analyst|manager|specialist)"
            r"|salesforce developer|sap |erp|data governance|data analytics|business intelligence|bi developer"
            r"|data platform|data quality|security administrator|automation (and )?tools?)",
            re.I,
        ),
    ),
    (
        "engineering",
        re.compile(
            r"\b(civil|mechanical|electrical|structural|chemical|process|manufacturing|industrial|mining|geotechnical"
            r"|environmental|hvac|construction|project engineer|field engineer|quality engineer|hardware|asic|fpga"
            r"|vlsi|thermal|supply base engineer|p\.? ?eng|\beit\b|mechatronics|controls engineer|rf engineer"
            r"|power systems|piping|estimator|surveyor|drafter|cad\b|maintenance engineer|reliability engineer"
            r"|automotive|aerospace|biomedical engineer|technologist|firmware|embedded|dft\b|jtag|silicon|semiconductor"
            r"|pcb|physical design|verification engineer|validation engineer|analog|mixed[- ]signal|photonics)",
            re.I,
        ),
    ),
    (
        "admin",
        re.compile(
            r"\b(administrative|admin(istrative)? assistant|executive assistant"
            r"|office (manager|administrator|assistant)|receptionist|clerk|data entry"
            r"|customer service representative|customer service|call cent(er|re)"
            r"|teller|front desk|secretary|bookkeep(er|ing)|payroll (clerk|administrator)|records|scheduler)",
            re.I,
        ),
    ),
    (
        "business",
        re.compile(
            r"\b(account executive|account manager|sales|marketing|finance|financial|accountant|accounting|audit"
            r"|tax\b|business analyst|product manager|product owner|product marketing|consultant|consulting"
            r"|human resources|\bhr\b|recruit|talent|people partner|operations|strategy|banker|relationship manager"
            r"|advisor|adviser|wealth|investment|portfolio|risk|compliance|legal|counsel|lawyer|paralegal|procurement"
            r"|buyer|partnership|business development|customer success|project manager|program manager|underwriter"
            r"|actuar|treasury|credit|economist|brand|communications|public relations|content strategist"
            r"|bank(ing)? (manager|associate|advisor)|branch manager|mortgage|fraud|client service|client specialist"
            r"|premier client|business systems? analyst|financial planner|loan)",
            re.I,
        ),
    ),
]


def classify(title: str) -> str | None:
    """Category from the job title alone, or None when the title doesn't say enough.

    Rules run in order: sales-flavoured engineer titles, then IT, traditional engineering,
    administrative, and business. A bare "Engineer" or "Associate" returns None so a model
    (or the "other" default) decides instead of a guess.
    """
    text = f" {title or ''} "
    for category, pattern in _RULES:
        if pattern.search(text):
            return category
    return None


# --------------------------------------------------------------------------------------------
# Text, hashing and duplicates
# --------------------------------------------------------------------------------------------
_TAGS = re.compile(r"<(script|style)\b.*?</\1>|<[^>]+>", re.I | re.S)
_BLOCK = re.compile(r"</?(p|div|li|ul|ol|br|h[1-6]|tr|section)\b[^>]*>", re.I)
_SPACES = re.compile(r"[ \t ]+")
_LINES = re.compile(r"\n\s*\n+")


def html_to_text(value: str, limit: int = 20_000) -> str:
    """Plain text from (possibly entity-escaped) HTML, paragraphs kept, capped at `limit` chars."""
    if not value:
        return ""
    text = html.unescape(value)
    if "&lt;" in value and "<" not in value:
        text = html.unescape(text)
    text = _BLOCK.sub("\n", text)
    text = html.unescape(_TAGS.sub(" ", text))
    text = _LINES.sub("\n\n", "\n".join(_SPACES.sub(" ", line).strip() for line in text.splitlines()))
    return text.strip()[:limit]


_COMPANY_SUFFIX = re.compile(
    r"[,.]?\s+(inc|incorporated|ltd|limited|llc|l\.l\.c|corp|corporation|co|company|plc|gmbh|ulc|lp)\.?$", re.I
)
_REQ_ID = re.compile(r"\b(r|jr|req|job)?[-_ ]?\d{4,}\b", re.I)
_PAREN = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_NON_WORD = re.compile(r"[^\w]+", re.UNICODE)


def normalise_company(name: str) -> str:
    value = (name or "").strip()
    while True:
        stripped = _COMPANY_SUFFIX.sub("", value)
        if stripped == value:
            break
        value = stripped
    return _NON_WORD.sub(" ", value.lower()).strip()


def normalise_title(title: str) -> str:
    value = _PAREN.sub(" ", (title or "").lower())
    value = re.sub(r"\s+-\s+(remote|hybrid|on-?site).*$", "", value)
    value = _REQ_ID.sub(" ", value)
    return _NON_WORD.sub(" ", value).strip()


def dedupe_key(company: str, title: str, city: str) -> str:
    """Same employer, same role, same city: the same job, wherever it was found."""
    return "|".join([normalise_company(company), normalise_title(title), (city or "").lower().strip()])[:300]


def content_hash(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(p or "" for p in parts).encode()).hexdigest()
