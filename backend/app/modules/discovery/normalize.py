"""Turn a source's listing into the shared shape: clean text, a type, a work mode, skills, and a
fingerprint that recognizes the same job posted on several sources (Phase 5)."""

import hashlib
import html
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from html.parser import HTMLParser
from typing import Any

from app.core.skills import find_skills
from app.modules.discovery.providers.base import RawListing

MAX_DESCRIPTION = 20_000


class _TextExtractor(HTMLParser):
    BLOCKS = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self._skip += 1
        elif tag == "li":
            self.parts.append("\n- ")
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self._skip:
            self._skip -= 1
        elif tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_to_text(value: str | None) -> str | None:
    """Plain text from HTML (also handles entity-escaped HTML, as Greenhouse sends)."""
    if not value:
        return None
    source = html.unescape(value) if "&lt;" in value else value
    parser = _TextExtractor()
    parser.feed(source)
    parser.close()
    text = "".join(parser.parts)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:MAX_DESCRIPTION] or None


def _fold(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


COMPANY_SUFFIXES = re.compile(
    r"\b(inc|incorporated|llc|ltd|limited|gmbh|ag|pvt|private|plc|corp|corporation|co|sa|bv|se)\b"
)
TITLE_NOISE = re.compile(r"\b(m w d|f m d|m f d|w m d|all genders?|remote|hybrid|onsite)\b")


def normalize_company(name: str) -> str:
    return re.sub(r"\s+", " ", COMPANY_SUFFIXES.sub("", _fold(name))).strip()


def normalize_title(title: str) -> str:
    folded = _fold(title)
    folded = TITLE_NOISE.sub("", folded)
    folded = re.sub(r"\bsr\b", "senior", folded)
    folded = re.sub(r"\bjr\b", "junior", folded)
    return re.sub(r"\s+", " ", folded).strip()


def normalize_location(location: str | None) -> str:
    if not location:
        return ""
    first = re.split(r"[,/|;(]", location)[0]
    return _fold(first)


def fingerprint(company: str, title: str, location: str | None) -> str:
    key = f"{normalize_company(company)}|{normalize_title(title)}|{normalize_location(location)}"
    return hashlib.sha256(key.encode()).hexdigest()[:40]


INTERN_RE = re.compile(
    r"\b(intern|interns|internship|internships|praktikum|praktikant|trainee|apprentice|"
    r"co-?op|working student|werkstudent|summer analyst|stagiaire|stage)\b",
    re.I,
)
PART_TIME_RE = re.compile(r"\b(part[- ]?time|teilzeit|minijob)\b", re.I)
CONTRACT_RE = re.compile(r"\b(contract|contractor|freelance|freelancer|temporary|temp)\b", re.I)
FULL_TIME_RE = re.compile(r"\b(full[- ]?time|permanent|vollzeit|festanstellung)\b", re.I)


def classify_type(title: str, hints: list[str], description: str | None) -> tuple[str, str]:
    """(type, reason). Title words outrank source hints, which outrank the description."""
    if INTERN_RE.search(title):
        return "internship", "title mentions an internship"
    joined = " ".join(h.replace("_", " ") for h in hints if h)
    if INTERN_RE.search(joined):
        return "internship", "source lists it as an internship"
    if PART_TIME_RE.search(title) or PART_TIME_RE.search(joined):
        return "part_time", "listed as part-time"
    if CONTRACT_RE.search(title) or CONTRACT_RE.search(joined):
        return "contract", "listed as contract or freelance"
    if FULL_TIME_RE.search(joined) or FULL_TIME_RE.search(title):
        return "full_time", "listed as full-time"
    head = (description or "")[:1500]
    if INTERN_RE.search(head):
        return "internship", "description describes an internship"
    if PART_TIME_RE.search(head):
        return "part_time", "description says part-time"
    if FULL_TIME_RE.search(description or ""):
        return "full_time", "description says full-time"
    if hints and any(h for h in hints):
        return "full_time", "regular job listing"
    return "other", "type not stated"


REMOTE_RE = re.compile(r"\b(remote|work from home|wfh|anywhere|home office|fully remote)\b", re.I)
HYBRID_RE = re.compile(r"\bhybrid\b", re.I)
ONSITE_RE = re.compile(r"\b(on-?site|in[- ]office|in person)\b", re.I)


def classify_work_mode(
    remote: bool | None, hint: str | None, title: str, location: str | None, description: str | None
) -> str | None:
    hint = (hint or "").lower()
    if hint in {"remote", "hybrid", "onsite"}:
        return hint
    if hint == "on-site":
        return "onsite"
    text = f"{title} {location or ''}"
    if HYBRID_RE.search(text):
        return "hybrid"
    if remote or REMOTE_RE.search(text):
        return "remote"
    if ONSITE_RE.search(text):
        return "onsite"
    head = (description or "")[:2000]
    if HYBRID_RE.search(head):
        return "hybrid"
    if REMOTE_RE.search(head) and "not remote" not in head.lower():
        return "remote"
    return "onsite" if location and remote is False else None


SENIOR_RE = re.compile(
    r"\b(senior|sr|lead|principal|staff|head of|director|manager|architect)\b", re.I
)
JUNIOR_RE = re.compile(r"\b(junior|jr|graduate|entry[- ]level|new grad|associate|fresher)\b", re.I)
YEARS_RE = re.compile(
    r"(\d{1,2})\s*\+?\s*(?:-\s*\d{1,2}\s*)?years?(?:'| of)?\s+(?:of\s+)?"
    r"(?:professional\s+|relevant\s+|work\s+)?experience",
    re.I,
)


def classify_experience(title: str, employment_type: str, description: str | None) -> str | None:
    if employment_type == "internship":
        return "fresher"
    if SENIOR_RE.search(title):
        return "senior"
    if JUNIOR_RE.search(title):
        return "entry"
    years = [int(y) for y in YEARS_RE.findall(description or "")]
    if years:
        least = min(years)
        if least <= 1:
            return "entry"
        if least <= 4:
            return "mid"
        return "senior"
    return None


DURATION_RE = re.compile(
    r"\b(\d{1,2})\s*(?:-|to)?\s*(?:\d{1,2}\s*)?(months?|monate|weeks?)\b", re.I
)


def internship_duration(text: str | None) -> int | None:
    match = DURATION_RE.search(text or "")
    if not match:
        return None
    number = int(match.group(1))
    months = number if match.group(2).lower().startswith(("month", "monat")) else round(number / 4)
    return months if 1 <= months <= 24 else None


DEADLINE_RE = re.compile(
    r"(?:apply by|deadline|applications close[sd]?(?: on)?)[:\s]+(\d{4}-\d{2}-\d{2})", re.I
)


@dataclass
class Normalized:
    fingerprint: str
    values: dict[str, Any] = field(default_factory=dict)


def normalize(raw: RawListing, attribution: str, expiry: datetime | None) -> Normalized:
    title = re.sub(r"\s+", " ", raw.title).strip()[:300]
    description = html_to_text(raw.description)
    employment_type, type_reason = classify_type(title, raw.type_hints, description)
    work_mode = classify_work_mode(raw.remote, raw.work_mode_hint, title, raw.location, description)
    experience = classify_experience(title, employment_type, description)
    skills_by_category = find_skills(f"{title}\n{' '.join(raw.tags)}\n{description or ''}")
    skills = [skill for group in skills_by_category.values() for skill in group]
    deadline = raw.deadline
    if deadline is None and description:
        found = DEADLINE_RE.search(description)
        if found:
            from app.modules.discovery.providers.base import parse_datetime

            deadline = parse_datetime(found.group(1))
    return Normalized(
        fingerprint=fingerprint(raw.company_name, title, raw.location),
        values={
            "title": title,
            "company_name": raw.company_name.strip()[:200],
            "company_domain": raw.company_domain,
            "company_logo_url": raw.company_logo_url,
            "location": (raw.location or None) and raw.location.strip()[:200],
            "country": raw.country,
            "work_mode": work_mode,
            "employment_type": employment_type,
            "experience_level": experience,
            "description": description,
            "skills": skills,
            "tags": [t[:60] for t in raw.tags if t][:20],
            "salary_min": raw.salary_min,
            "salary_max": raw.salary_max
            if raw.salary_min is None or raw.salary_max is None or raw.salary_max >= raw.salary_min
            else None,
            "salary_currency": raw.salary_currency,
            "salary_period": raw.salary_period,
            "duration_months": internship_duration(description)
            if employment_type == "internship"
            else None,
            "apply_url": raw.apply_url,
            "source": raw.source,
            "source_url": raw.source_url,
            "attribution": attribution,
            "posted_at": raw.posted_at,
            "deadline": deadline,
            "expires_at": expiry,
            "classification": {
                "type_reason": type_reason,
                "type_hints": [h for h in raw.type_hints if h],
            },
        },
    )


def content_hash(values: dict[str, Any]) -> str:
    key = "|".join(str(values.get(k)) for k in ("title", "description", "location", "apply_url"))
    return hashlib.sha256(key.encode()).hexdigest()[:32]
