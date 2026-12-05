from fastapi import APIRouter

from voice_safety.api.routes.analytics import router as analytics_router
from voice_safety.api.routes.audits import router as audits_router
from voice_safety.api.routes.calls import router as calls_router
from voice_safety.api.routes.findings import router as findings_router
from voice_safety.api.routes.health import router as health_router
from voice_safety.api.routes.incidents import router as incidents_router
from voice_safety.api.routes.policies import router as policies_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(calls_router)
api_router.include_router(audits_router)
api_router.include_router(findings_router)
api_router.include_router(incidents_router)
api_router.include_router(analytics_router)
api_router.include_router(policies_router)
