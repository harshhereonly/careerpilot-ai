from uuid import UUID

from fastapi import APIRouter, Response, status

from app.modules.auth.deps import CurrentUser, DbSession
from app.modules.profile import service
from app.modules.profile.schemas import FactIn, FactUpdate, PreferencesIn, ProfileBundle, ProfileIn
from app.modules.resumes.schemas import FactOut

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("", response_model=ProfileBundle)
def read_profile(user: CurrentUser, db: DbSession) -> ProfileBundle:
    return service.bundle(db, user.id)


@router.put("", response_model=ProfileBundle)
def update_profile(body: ProfileIn, user: CurrentUser, db: DbSession) -> ProfileBundle:
    service.save_profile(db, user.id, body)
    return service.bundle(db, user.id)


@router.put("/preferences", response_model=ProfileBundle)
def update_preferences(body: PreferencesIn, user: CurrentUser, db: DbSession) -> ProfileBundle:
    service.save_preferences(db, user.id, body)
    return service.bundle(db, user.id)


@router.post("/onboarding/complete", response_model=ProfileBundle)
def finish_onboarding(user: CurrentUser, db: DbSession) -> ProfileBundle:
    service.complete_onboarding(db, user.id)
    return service.bundle(db, user.id)


@router.get("/facts", response_model=list[FactOut])
def list_facts(user: CurrentUser, db: DbSession) -> list[FactOut]:
    return [FactOut.model_validate(f) for f in service.list_facts(db, user.id)]


@router.post("/facts", response_model=FactOut, status_code=status.HTTP_201_CREATED)
def add_fact(body: FactIn, user: CurrentUser, db: DbSession) -> FactOut:
    return FactOut.model_validate(service.add_fact(db, user.id, body))


@router.patch("/facts/{fact_id}", response_model=FactOut)
def edit_fact(fact_id: UUID, body: FactUpdate, user: CurrentUser, db: DbSession) -> FactOut:
    return FactOut.model_validate(service.edit_fact(db, user.id, fact_id, body))


@router.delete("/facts/{fact_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_fact(fact_id: UUID, user: CurrentUser, db: DbSession) -> Response:
    service.delete_fact(db, user.id, fact_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/skills/import/{resume_id}", response_model=ProfileBundle)
def import_skills(resume_id: UUID, user: CurrentUser, db: DbSession) -> ProfileBundle:
    """Merge skills found in a resume into the profile's lists (the user reviews them there)."""
    service.import_resume_skills(db, user.id, resume_id)
    return service.bundle(db, user.id)
