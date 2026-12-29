"""Resume lifecycle: upload, parse, version, analyze, download, delete.

Files go to private storage under ``<user_id>/<resume_id>/v<n>.<ext>`` using the caller's own token,
so storage policies apply as well as the database's row-level security.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import structlog
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.ai import AIError, AIProvider
from app.core.config import get_settings
from app.core.errors import InvalidRequestError, NotFoundError, PayloadTooLargeError
from app.core.ownership import get_owned_or_404, owned_select
from app.core.storage import FileStorage, object_path
from app.models import CandidateFact, CandidateProfile, Resume, ResumeSkill, ResumeVersion
from app.modules.resumes import analysis, parsing
from app.modules.resumes.schemas import ResumeDetail, ResumeOut, ResumeUpdate, VersionOut

log = structlog.get_logger(__name__)
MAX_RESUMES = 20


def check_size(data: bytes) -> None:
    limit = get_settings().max_upload_bytes
    if len(data) > limit:
        raise PayloadTooLargeError(f"Files can be at most {limit // (1024 * 1024)} MB.")
    if not data:
        raise InvalidRequestError("The file is empty.", code="empty_file")


def _parse_into(target: Resume | ResumeVersion, kind: parsing.FileKind, data: bytes) -> None:
    """Fill parsed_text/parsed_data. Parse problems are recorded, not raised: the file is kept."""
    try:
        text = parsing.extract_text(kind, data)
    except parsing.ParseError as exc:
        target.parsed_text = None
        target.parsed_data = {"error": str(exc)}
        return
    target.parsed_text = text
    target.parsed_data = parsing.extract(text).as_dict()


def _apply_parse(db: Session, resume: Resume) -> None:
    error = resume.parsed_data.get("error") if resume.parsed_data else None
    resume.parse_status = "failed" if error or not resume.parsed_text else "parsed"
    resume.parse_error = error
    db.execute(delete(ResumeSkill).where(ResumeSkill.resume_id == resume.id))
    if resume.parse_status == "parsed" and resume.parsed_text:
        extraction = parsing.extract(resume.parsed_text)
        resume.analysis = analysis.analyze(resume.parsed_text, extraction)
        resume.analyzed_at = datetime.now(UTC)
        for category, skills in extraction.skills.items():
            for skill in skills:
                db.add(
                    ResumeSkill(
                        user_id=resume.user_id, resume_id=resume.id, skill=skill, category=category
                    )
                )
    else:
        resume.analysis = {}
        resume.analyzed_at = None


def _store(
    storage: FileStorage, token: str, user_id: UUID, resume_id: UUID, version: int,
    kind: parsing.FileKind, data: bytes,
) -> str:  # fmt: skip
    path = object_path(user_id, str(resume_id), f"v{version}.{kind}")
    storage.upload(
        token, get_settings().storage_resumes_bucket, path, data, parsing.MIME_TYPES[kind]
    )
    return path


def _discard(storage: FileStorage, token: str, paths: list[str]) -> None:
    try:
        storage.delete(token, get_settings().storage_resumes_bucket, paths)
    except Exception:  # best effort cleanup after a failed database write
        log.warning("resume_cleanup_failed", count=len(paths))


def upload(
    db: Session, storage: FileStorage, token: str, user_id: UUID,
    filename: str, data: bytes, name: str | None,
) -> Resume:  # fmt: skip
    check_size(data)
    kind = parsing.detect_kind(data)
    count = db.scalar(select(func.count()).select_from(Resume).where(Resume.user_id == user_id))
    if (count or 0) >= MAX_RESUMES:
        raise InvalidRequestError(
            f"You can keep up to {MAX_RESUMES} resumes. Delete one first.", code="too_many_resumes"
        )
    resume_id = uuid4()
    safe_name = (filename or f"resume.{kind}").rsplit("/", 1)[-1][:200]
    path = _store(storage, token, user_id, resume_id, 1, kind, data)
    resume = Resume(
        id=resume_id,
        user_id=user_id,
        name=(name or safe_name.rsplit(".", 1)[0] or "Resume")[:120],
        storage_path=path,
        original_filename=safe_name,
        mime_type=parsing.MIME_TYPES[kind],
        size_bytes=len(data),
        sha256=parsing.sha256(data),
        version=1,
        is_default=(count or 0) == 0,
        tags=[],
    )
    _parse_into(resume, kind, data)
    try:
        db.add(resume)
        db.flush()
        db.add(_version_row(resume, 1, path, safe_name, kind, data))
        _apply_parse(db, resume)
        db.commit()
    except Exception:
        db.rollback()
        _discard(storage, token, [path])
        raise
    db.refresh(resume)
    return resume


def _version_row(
    resume: Resume, version: int, path: str, filename: str, kind: parsing.FileKind, data: bytes
) -> ResumeVersion:
    return ResumeVersion(
        user_id=resume.user_id,
        resume_id=resume.id,
        version=version,
        storage_path=path,
        original_filename=filename,
        mime_type=parsing.MIME_TYPES[kind],
        size_bytes=len(data),
        sha256=parsing.sha256(data),
        parsed_text=resume.parsed_text,
        parsed_data=resume.parsed_data,
    )


def replace(
    db: Session, storage: FileStorage, token: str, user_id: UUID, resume_id: UUID,
    filename: str, data: bytes,
) -> Resume:  # fmt: skip
    """Upload a new file as the next version. Earlier versions and their files stay untouched."""
    resume = get_owned_or_404(db, Resume, resume_id, user_id)
    check_size(data)
    kind = parsing.detect_kind(data)
    latest = db.scalar(
        select(func.max(ResumeVersion.version)).where(ResumeVersion.resume_id == resume.id)
    )
    version = max(latest or 0, resume.version) + 1
    safe_name = (filename or f"resume.{kind}").rsplit("/", 1)[-1][:200]
    path = _store(storage, token, user_id, resume.id, version, kind, data)
    try:
        resume.version = version
        resume.storage_path = path
        resume.original_filename = safe_name
        resume.mime_type = parsing.MIME_TYPES[kind]
        resume.size_bytes = len(data)
        resume.sha256 = parsing.sha256(data)
        _parse_into(resume, kind, data)
        db.add(_version_row(resume, version, path, safe_name, kind, data))
        _apply_parse(db, resume)
        db.commit()
    except Exception:
        db.rollback()
        _discard(storage, token, [path])
        raise
    db.refresh(resume)
    return resume


def list_resumes(db: Session, user_id: UUID) -> list[ResumeOut]:
    rows = db.scalars(
        owned_select(Resume, user_id).order_by(Resume.is_default.desc(), Resume.created_at.desc())
    ).all()
    skills = _skills_by_resume(db, user_id)
    return [_out(row, skills.get(row.id, [])) for row in rows]


def _skills_by_resume(db: Session, user_id: UUID) -> dict[UUID, list[str]]:
    result: dict[UUID, list[str]] = {}
    for row in db.scalars(owned_select(ResumeSkill, user_id).order_by(ResumeSkill.created_at)):
        result.setdefault(row.resume_id, []).append(row.skill)
    return result


def _out(row: Resume, skills: list[str]) -> ResumeOut:
    out = ResumeOut.model_validate(row)
    out.skills = skills
    completeness = (row.analysis or {}).get("completeness")
    out.completeness = completeness if isinstance(completeness, int) else None
    return out


def detail(db: Session, user_id: UUID, resume_id: UUID) -> ResumeDetail:
    row = get_owned_or_404(db, Resume, resume_id, user_id)
    versions = db.scalars(
        owned_select(ResumeVersion, user_id)
        .where(ResumeVersion.resume_id == row.id)
        .order_by(ResumeVersion.version.desc())
    ).all()
    skills = _skills_by_resume(db, user_id).get(row.id, [])
    base = _out(row, skills)
    return ResumeDetail(
        **base.model_dump(),
        parsed_text=row.parsed_text,
        parsed_data=row.parsed_data,
        analysis=row.analysis,
        analyzed_at=row.analyzed_at,
        versions=[VersionOut.model_validate(v) for v in versions],
    )


def update_resume(db: Session, user_id: UUID, resume_id: UUID, body: ResumeUpdate) -> None:
    row = get_owned_or_404(db, Resume, resume_id, user_id)
    if body.name is not None:
        row.name = body.name
    if body.tags is not None:
        row.tags = body.tags
    db.commit()


def set_primary(db: Session, user_id: UUID, resume_id: UUID) -> None:
    row = get_owned_or_404(db, Resume, resume_id, user_id)
    # Clear first: the partial unique index allows only one default per user.
    db.execute(
        update(Resume)
        .where(Resume.user_id == user_id, Resume.is_default.is_(True), Resume.id != row.id)
        .values(is_default=False)
    )
    db.flush()
    row.is_default = True
    db.commit()


def download_url(
    db: Session, storage: FileStorage, token: str, user_id: UUID, resume_id: UUID,
    version: int | None,
) -> tuple[str, str]:  # fmt: skip
    row = get_owned_or_404(db, Resume, resume_id, user_id)
    path, filename = row.storage_path, row.original_filename or "resume"
    if version is not None and version != row.version:
        found = db.scalars(
            owned_select(ResumeVersion, user_id).where(
                ResumeVersion.resume_id == row.id, ResumeVersion.version == version
            )
        ).one_or_none()
        if found is None:
            raise NotFoundError("That version does not exist.")
        path, filename = found.storage_path, found.original_filename
    if not path:
        raise NotFoundError("This resume has no file.")
    return storage.signed_url(token, get_settings().storage_resumes_bucket, path, 300), filename


def remove(db: Session, storage: FileStorage, token: str, user_id: UUID, resume_id: UUID) -> None:
    row = get_owned_or_404(db, Resume, resume_id, user_id)
    paths = set(
        db.scalars(
            select(ResumeVersion.storage_path).where(
                ResumeVersion.user_id == user_id, ResumeVersion.resume_id == row.id
            )
        )
    )
    if row.storage_path:
        paths.add(row.storage_path)
    # Files first: if storage refuses, the row stays and the user can retry; no orphaned files.
    if paths:
        storage.delete(token, get_settings().storage_resumes_bucket, sorted(paths))
    was_default = row.is_default
    db.delete(row)
    db.flush()
    if was_default:
        newest = db.scalars(
            owned_select(Resume, user_id).order_by(Resume.created_at.desc()).limit(1)
        ).one_or_none()
        if newest is not None:
            newest.is_default = True
    db.commit()


AI_SYSTEM = (
    "You review student and early-career resumes. Use only information that appears in the "
    "resume text you are given. Never invent employers, degrees, dates, numbers or skills. When "
    "something is missing, say it is missing instead of guessing. Reply with JSON only."
)
AI_PROMPT = """Review this resume and reply with JSON of exactly this shape:
{{"summary": "two sentences describing the candidate, using only facts from the resume",
 "strengths": ["..."], "improvements": ["specific, actionable suggestions"],
 "suitable_roles": ["role titles this resume already supports"],
 "keywords_to_consider": ["skills or terms often asked for in those roles that the resume does not
 mention; the candidate should add them only if they truly have them"]}}

Resume text:
<<<
{text}
>>>"""


def reanalyze(db: Session, user_id: UUID, resume_id: UUID, ai: AIProvider | None) -> Resume:
    row = get_owned_or_404(db, Resume, resume_id, user_id)
    if not row.parsed_text:
        raise InvalidRequestError("This resume has no readable text to analyze.", code="not_parsed")
    result: dict[str, Any] = analysis.analyze(row.parsed_text, parsing.extract(row.parsed_text))
    if ai is None:
        result["ai"] = None
        result["ai_status"] = "not_configured"
    else:
        try:
            answer = ai.generate(AI_SYSTEM, AI_PROMPT.format(text=row.parsed_text[:20000]),
                                 json_output=True, temperature=0.2)  # fmt: skip
            data = answer.json()
            if not isinstance(data, dict):
                raise AIError("The AI provider returned an unexpected shape.")
            result["ai"] = {
                key: data.get(key)
                for key in ("summary", "strengths", "improvements", "suitable_roles",
                            "keywords_to_consider")
            }  # fmt: skip
            result["ai_status"] = "ok"
            result["ai_provider"] = f"{answer.provider}/{answer.model}"
        except AIError as exc:
            result["ai"] = None
            result["ai_status"] = "failed"
            result["ai_error"] = exc.message
    row.analysis = result
    row.analyzed_at = datetime.now(UTC)
    db.commit()
    db.refresh(row)
    return row


def suggest_facts(db: Session, user_id: UUID, resume_id: UUID) -> list[CandidateFact]:
    """Create unverified facts from the resume's own lines. The user confirms or deletes each."""
    row = get_owned_or_404(db, Resume, resume_id, user_id)
    sections = (row.parsed_data or {}).get("sections") or {}
    if not isinstance(sections, dict) or not sections:
        return []
    profile = db.scalars(owned_select(CandidateProfile, user_id)).one_or_none()
    if profile is None:
        profile = CandidateProfile(user_id=user_id)
        db.add(profile)
        db.flush()
    existing = {
        text.casefold()
        for text in db.scalars(select(CandidateFact.fact).where(CandidateFact.user_id == user_id))
    }
    created: list[CandidateFact] = []
    for category, line in parsing.fact_candidates({k: str(v) for k, v in sections.items()}):
        if line.casefold() in existing:
            continue
        fact = CandidateFact(
            user_id=user_id,
            profile_id=profile.id,
            resume_id=row.id,
            category=category,
            fact=line,
            source=f"resume:{row.name} v{row.version}",
            verified=False,
        )
        db.add(fact)
        created.append(fact)
    db.commit()
    for fact in created:
        db.refresh(fact)
    return created
