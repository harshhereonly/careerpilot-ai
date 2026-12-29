"""Cover letters: grounded generation, every saved text kept as a version, private PDF export."""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.ai import AIError, AIProvider
from app.core.errors import InvalidRequestError, NotFoundError
from app.core.ownership import get_owned_or_404, owned_select
from app.core.storage import FileStorage, object_path
from app.models import CandidateProfile, CoverLetter, CoverLetterVersion
from app.modules.writing import context, pdf, quality
from app.modules.writing.ai_json import generate_json, text_field
from app.modules.writing.schemas import (
    GenerateLetterIn,
    LetterDetail,
    LetterIn,
    LetterOut,
    LetterUpdate,
    LetterVersionOut,
)

BUCKET = "documents"
TONES = {
    "friendly": "warm and personable",
    "professional": "professional and confident",
    "concise": "brief: three short paragraphs",
}
SYSTEM = (
    "You write cover letters for a student or early-career candidate. Use ONLY the facts under "
    "CANDIDATE FACTS, ROLE and COMPANY RESEARCH. Never invent experience, grades, numbers, "
    "employers, tools or company details; if something is missing, leave it out. No "
    "placeholders such as [Company] and no fact ids in the letter. 250-380 words, 3-4 "
    "paragraphs, plain text with blank lines between paragraphs, start with 'Dear Hiring "
    "Manager,' unless a recipient name is given, end with 'Sincerely,' and the candidate's name "
    'if given. Return JSON: {"title": "short title", "body": "...", "explanation": "2 '
    'sentences on which facts you matched to the role", "facts_used": ["F1", "P2", ...]}'
)


def _grounding_text(letter: CoverLetter) -> str:
    meta = letter.generation_meta or {}
    return f"{meta.get('grounding', '')}\n{meta.get('extra_context') or ''}"


def _add_version(db: Session, letter: CoverLetter, note: str) -> None:
    db.add(
        CoverLetterVersion(
            user_id=letter.user_id,
            cover_letter_id=letter.id,
            version=letter.version,
            body=letter.body,
            note=note,
        )
    )


def _refresh_quality(letter: CoverLetter) -> None:
    meta = dict(letter.generation_meta or {})
    grounding = _grounding_text(letter) if meta.get("grounding") else ""
    meta["quality"] = quality.check_letter(
        letter.body, company=letter.company_name, grounding_text=grounding
    )
    letter.generation_meta = meta


def generate(db: Session, user_id: UUID, ai: AIProvider, body: GenerateLetterIn) -> CoverLetter:
    if body.opportunity_id is None and not (body.company_name and body.role_title):
        raise InvalidRequestError(
            "Choose an opportunity, or give the company and role.", code="no_role"
        )
    override = {
        "title": body.role_title,
        "company": body.company_name,
        "description": (body.job_description or "")[:3000] or None,
    }
    g = context.build(
        db,
        user_id,
        opportunity_id=body.opportunity_id,
        resume_id=body.resume_id,
        role_override=override,
    )
    if "verified_facts" in g.missing and "profile" in g.missing:
        raise InvalidRequestError(
            "Add your profile or some verified facts first, so the letter has something true "
            "to say.",
            code="no_grounding",
        )
    prompt = (
        f"Tone: {TONES[body.tone]}.\nCandidate name: {g.candidate_name or '(not given)'}\n\n"
        f"{g.prompt_block()}"
        + (
            f"\n\nThe candidate also asked to mention (their own words): {body.extra_context}"
            if body.extra_context
            else ""
        )
    )
    data, model = generate_json(ai, db, user_id, SYSTEM, prompt, "cover_letter")
    text = text_field(data, "body", 12000)
    if not text:
        raise AIError("The AI answer had no letter text. Try again.")
    known = g.known_ids()
    cited = [str(i) for i in data.get("facts_used") or [] if isinstance(i, str)]
    company = g.role.get("company")
    role = g.role.get("title")
    letter = CoverLetter(
        user_id=user_id,
        opportunity_id=body.opportunity_id,
        resume_id=g.resume_id,
        title=text_field(data, "title", 150) or f"{role or 'Role'} at {company or 'company'}",
        company_name=company,
        role_title=role,
        body=text,
        version=1,
        ai_provider=model.split(":")[0],
        ai_model=model,
        generation_meta={
            "tone": body.tone,
            "explanation": text_field(data, "explanation", 1000),
            "facts_used": [
                {"id": i, "text": g.items.get(i) or g.research.get(i, {}).get("text", "")}
                for i in dict.fromkeys(cited)
                if i in known
            ],
            "grounding": g.prompt_block(),
            "missing": g.missing,
            "extra_context": body.extra_context,
        },
    )
    _refresh_quality(letter)
    db.add(letter)
    db.flush()
    _add_version(db, letter, "generated")
    db.commit()
    db.refresh(letter)
    return letter


def create(db: Session, user_id: UUID, body: LetterIn) -> CoverLetter:
    letter = CoverLetter(user_id=user_id, **body.model_dump(), version=1, generation_meta={})
    _refresh_quality(letter)
    db.add(letter)
    db.flush()
    _add_version(db, letter, "written by you")
    db.commit()
    db.refresh(letter)
    return letter


def update(db: Session, user_id: UUID, letter_id: UUID, body: LetterUpdate) -> None:
    letter = get_owned_or_404(db, CoverLetter, letter_id, user_id)
    if body.title is not None:
        letter.title = body.title
    if body.status is not None:
        letter.status = body.status
    if body.body is not None and body.body != letter.body:
        letter.body = body.body
        letter.version += 1
        _refresh_quality(letter)
        _add_version(db, letter, body.note or "edited")
    db.commit()


def restore(db: Session, user_id: UUID, letter_id: UUID, version: int) -> None:
    old = _version(db, user_id, letter_id, version)
    update(db, user_id, letter_id, LetterUpdate(body=old.body, note=f"restored v{version}"))


def _version(db: Session, user_id: UUID, letter_id: UUID, version: int) -> CoverLetterVersion:
    row = db.scalars(
        owned_select(CoverLetterVersion, user_id).where(
            CoverLetterVersion.cover_letter_id == letter_id, CoverLetterVersion.version == version
        )
    ).one_or_none()
    if row is None:
        raise NotFoundError("That version does not exist.")
    return row


def export_pdf(
    db: Session, user_id: UUID, letter_id: UUID, storage: FileStorage, token: str
) -> CoverLetterVersion:
    letter = get_owned_or_404(db, CoverLetter, letter_id, user_id)
    current = _version(db, user_id, letter.id, letter.version)
    if current.storage_path:
        return current
    profile = db.scalars(
        select(CandidateProfile).where(CandidateProfile.user_id == user_id)
    ).one_or_none()
    contact_bits = [profile.location, profile.phone] if profile else []
    data = pdf.render(
        letter.body,
        name=profile.full_name if profile else None,
        contact_line=" | ".join(b for b in contact_bits if b) or None,
    )
    path = object_path(user_id, "cover-letters", str(letter.id), f"v{letter.version}.pdf")
    storage.upload(token, BUCKET, path, data, "application/pdf")
    current.storage_path = path
    db.commit()
    return current


def download_url(
    db: Session,
    user_id: UUID,
    letter_id: UUID,
    version: int | None,
    storage: FileStorage,
    token: str,
) -> str:
    letter = get_owned_or_404(db, CoverLetter, letter_id, user_id)
    row = _version(db, user_id, letter.id, version or letter.version)
    if not row.storage_path:
        raise NotFoundError("Export this version as a PDF first.")
    return storage.signed_url(token, BUCKET, row.storage_path)


def remove(db: Session, user_id: UUID, letter_id: UUID, storage: FileStorage, token: str) -> None:
    letter = get_owned_or_404(db, CoverLetter, letter_id, user_id)
    paths = [
        p
        for p in db.scalars(
            select(CoverLetterVersion.storage_path).where(
                CoverLetterVersion.cover_letter_id == letter.id,
                CoverLetterVersion.storage_path.is_not(None),
            )
        )
        if p
    ]
    if paths:
        storage.delete(token, BUCKET, paths)  # files first: no orphaned private documents
    db.delete(letter)
    db.commit()


def _out(db: Session, letter: CoverLetter, has_pdf: bool) -> LetterOut:
    meta = letter.generation_meta or {}
    return LetterOut(
        id=letter.id,
        title=letter.title,
        company_name=letter.company_name,
        role_title=letter.role_title,
        opportunity_id=letter.opportunity_id,
        resume_id=letter.resume_id,
        body=letter.body,
        status=letter.status,
        version=letter.version,
        ai_model=letter.ai_model,
        explanation=meta.get("explanation"),
        facts_used=list(meta.get("facts_used") or []),
        quality=meta.get("quality") or {},
        has_pdf=has_pdf,
        created_at=letter.created_at,
        updated_at=letter.updated_at,
    )


def list_letters(db: Session, user_id: UUID) -> list[LetterOut]:
    letters = db.scalars(
        owned_select(CoverLetter, user_id).order_by(CoverLetter.updated_at.desc()).limit(500)
    ).all()
    rows = db.execute(
        select(CoverLetterVersion.cover_letter_id, CoverLetterVersion.version).where(
            CoverLetterVersion.user_id == user_id, CoverLetterVersion.storage_path.is_not(None)
        )
    )
    with_pdf = {(letter_id, version) for letter_id, version in rows}
    return [_out(db, letter, (letter.id, letter.version) in with_pdf) for letter in letters]


def one(db: Session, user_id: UUID, letter_id: UUID) -> LetterDetail:
    letter = get_owned_or_404(db, CoverLetter, letter_id, user_id)
    versions = db.scalars(
        owned_select(CoverLetterVersion, user_id)
        .where(CoverLetterVersion.cover_letter_id == letter.id)
        .order_by(CoverLetterVersion.version.desc())
    ).all()
    current_pdf = any(v.version == letter.version and v.storage_path for v in versions)
    out: dict[str, Any] = _out(db, letter, current_pdf).model_dump()
    return LetterDetail(
        **out,
        versions=[
            LetterVersionOut(
                version=v.version,
                body=v.body,
                note=v.note,
                has_pdf=bool(v.storage_path),
                created_at=v.created_at,
            )
            for v in versions
        ],
    )
