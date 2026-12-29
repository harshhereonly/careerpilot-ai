from fastapi import APIRouter

from app.modules.auth.deps import CurrentUser, DbSession
from app.modules.profile import service
from app.modules.profile.schemas import PreferencesIn, ProfileBundle, ProfileIn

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
