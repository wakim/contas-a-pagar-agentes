"""Configuração pública consumida pela interface (sem segredos)."""

from fastapi import APIRouter

from app.config import settings
from app.schemas import AppConfigOut

router = APIRouter(prefix="/api", tags=["config"])


@router.get("/config", response_model=AppConfigOut)
def get_config():
    """Limite de aprovação e tentativas vêm do backend, não da UI."""
    return AppConfigOut(
        approval_threshold_cents=settings.approval_threshold_cents,
        max_extraction_attempts=settings.max_extraction_attempts,
        llm_provider=settings.llm_provider,
    )
