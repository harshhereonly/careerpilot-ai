"""Reading uploaded resumes: file-type checks, text extraction and literal, rule-based extraction.

Nothing here invents information. Every extracted value is a substring of the document's text;
the user then confirms what is true before it is used anywhere else.
"""

import hashlib
import io
import re
import zipfile
from dataclasses import dataclass, field
from typing import Any, Literal

from app.core.errors import InvalidRequestError
from app.core.skills import find_skills

FileKind = Literal["pdf", "docx"]
MIME_TYPES: dict[FileKind, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
MAX_PAGES = 30
MAX_TEXT = 100_000


def detect_kind(data: bytes) -> FileKind:
    """Decide the type from the file's bytes, never from its name or the browser's claim."""
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if "word/document.xml" in archive.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            pass
    raise InvalidRequestError(
        "Only PDF and Word (.docx) files are accepted.", code="unsupported_file_type"
    )


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ParseError(Exception):
    """The file is the right type but its text could not be read."""


def extract_text(kind: FileKind, data: bytes) -> str:
    try:
        text = _pdf_text(data) if kind == "pdf" else _docx_text(data)
    except ParseError:
        raise
    except Exception as exc:  # parsers raise many types for damaged files
        raise ParseError("The file could not be read. It may be damaged.") from exc
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < 40:
        raise ParseError(
            "Almost no text could be read. If this is a scanned image, upload a PDF exported "
            "from your editor instead."
        )
    return text[:MAX_TEXT]


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted and not reader.decrypt(""):
        raise ParseError("This PDF is password protected. Upload an unprotected copy.")
    return "\n".join((page.extract_text() or "") for page in reader.pages[:MAX_PAGES])


def _docx_text(data: bytes) -> str:
    from docx import Document

    document = Document(io.BytesIO(data))
    lines = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            lines.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(lines)


SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "summary": ("summary", "profile", "objective", "about me", "professional summary"),
    "education": ("education", "academic background", "academics", "qualifications"),
    "experience": (
        "experience",
        "work experience",
        "professional experience",
        "employment",
        "internships",
        "internship experience",
    ),
    "projects": ("projects", "academic projects", "personal projects", "key projects"),
    "skills": ("skills", "technical skills", "core skills", "skills and tools", "tech stack"),
    "certifications": ("certifications", "certificates", "licenses", "courses"),
    "achievements": ("achievements", "awards", "honors", "honours", "accomplishments"),
    "activities": (
        "activities",
        "extracurricular activities",
        "leadership",
        "volunteering",
        "positions of responsibility",
    ),
}
_HEADING_TO_SECTION = {
    alias: name for name, aliases in SECTION_ALIASES.items() for alias in aliases
}

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<!\w)(\+?\d[\d\s().-]{8,16}\d)(?!\w)")
URL_RE = re.compile(
    r"(?:https?://)?(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}/[^\s,;|)]*", re.I
)
YEAR_RE = re.compile(r"\b(19[5-9]\d|20\d\d)\b")
BULLET_RE = re.compile(r"^[\s•●▪◦\-*–·]+")


@dataclass
class Extraction:
    sections: dict[str, str] = field(default_factory=dict)
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    skills: dict[str, list[str]] = field(default_factory=dict)
    name_guess: str | None = None
    word_count: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "sections": self.sections,
            "emails": self.emails,
            "phones": self.phones,
            "links": self.links,
            "skills": self.skills,
            "name_guess": self.name_guess,
            "word_count": self.word_count,
        }


def _heading(line: str) -> str | None:
    cleaned = re.sub(r"[:\-–|]+$", "", line.strip()).strip().casefold()
    if not cleaned or len(cleaned) > 40:
        return None
    return _HEADING_TO_SECTION.get(cleaned)


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        key = value.casefold()
        if key not in seen:
            seen.add(key)
            out.append(value)
    return out


def extract(text: str) -> Extraction:
    lines = [line.strip() for line in text.splitlines()]
    result = Extraction(word_count=len(text.split()))

    current: str | None = None
    buckets: dict[str, list[str]] = {}
    for line in lines:
        section = _heading(line)
        if section:
            current = section
            buckets.setdefault(section, [])
            continue
        if current and line:
            buckets[current].append(line)
    result.sections = {name: "\n".join(body) for name, body in buckets.items() if body}

    result.emails = _unique(EMAIL_RE.findall(text))[:5]
    phones = [re.sub(r"\s+", " ", p).strip() for p in PHONE_RE.findall(text)]
    result.phones = _unique([p for p in phones if 10 <= sum(c.isdigit() for c in p) <= 15])[:3]
    result.links = _unique([u.rstrip(".") for u in URL_RE.findall(text) if "@" not in u])[:10]
    result.skills = find_skills(text)

    for line in lines[:5]:
        words = line.split()
        if (
            2 <= len(words) <= 5
            and not any(ch.isdigit() for ch in line)
            and "@" not in line
            and _heading(line) is None
            and all(word[:1].isupper() for word in words if word.isalpha())
        ):
            result.name_guess = line
            break
    return result


FACT_SECTIONS: dict[str, str] = {
    "education": "education",
    "experience": "experience",
    "projects": "project",
    "certifications": "certification",
    "achievements": "award",
    "activities": "activity",
}


def fact_candidates(sections: dict[str, str], limit: int = 40) -> list[tuple[str, str]]:
    """(category, text) pairs: lines from the resume a user may confirm as facts about themself."""
    out: list[tuple[str, str]] = []
    for section, category in FACT_SECTIONS.items():
        for raw in sections.get(section, "").splitlines():
            line = BULLET_RE.sub("", raw).strip()
            if 15 <= len(line) <= 300:
                out.append((category, line))
    seen: set[str] = set()
    unique: list[tuple[str, str]] = []
    for category, line in out:
        if line.casefold() not in seen:
            seen.add(line.casefold())
            unique.append((category, line))
    return unique[:limit]
