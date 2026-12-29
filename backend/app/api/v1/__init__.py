from fastapi import APIRouter

from app.api.v1 import health
from app.modules.account.router import router as account_router
from app.modules.analytics.router import router as analytics_router
from app.modules.applications.router import router as applications_router
from app.modules.auth.router import router as auth_router
from app.modules.contacts.router import router as contacts_router
from app.modules.discovery.router import router as discovery_router
from app.modules.email_discovery.router import router as email_discovery_router
from app.modules.gmail.router import router as gmail_router
from app.modules.opportunities.router import router as opportunities_router
from app.modules.profile.router import router as profile_router
from app.modules.research.router import router as research_router
from app.modules.resumes.router import router as resumes_router
from app.modules.writing.router import router as writing_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth_router)
api_router.include_router(analytics_router)
api_router.include_router(profile_router)
api_router.include_router(resumes_router)
api_router.include_router(discovery_router)
api_router.include_router(opportunities_router)
api_router.include_router(applications_router)
api_router.include_router(contacts_router)
api_router.include_router(email_discovery_router)
api_router.include_router(research_router)
api_router.include_router(writing_router)
api_router.include_router(gmail_router)
api_router.include_router(account_router)
