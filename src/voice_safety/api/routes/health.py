from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from voice_safety import __version__
from voice_safety.api.dependencies import db_session
from voice_safety.api.schemas import HealthResponse
from voice_safety.core.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
@router.get("/api/v1/health", response_model=HealthResponse)
def health(db: Session = Depends(db_session)) -> HealthResponse:
    settings = get_settings()
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"
    return HealthResponse(
        status="ok" if db_status == "ok" else "degraded",
        database=db_status,
        llm_provider=settings.llm_provider,
        audit_sync=settings.audit_sync,
        version=__version__,
    )
