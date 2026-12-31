from dataclasses import asdict

from config import settings
from dependencies import CurrentUser
from fastapi import APIRouter
from services import quota, rate_limit

from api.schemas import AiQuotaOut, MeOut

router = APIRouter(tags=["me"])


@router.get("/me", response_model=MeOut)
async def get_me(user: CurrentUser) -> MeOut:
    return MeOut(**asdict(user), batch_supported=settings.llm_provider == "gemini")


@router.get("/me/ai-quota", response_model=AiQuotaOut)
async def get_ai_quota(_: CurrentUser, model: str | None = None) -> AiQuotaOut:
    name = (model or "").strip() or settings.llm_model
    used, left = quota.daily_calls(name)
    return AiQuotaOut(
        daily_calls_used=used, daily_calls_left=left, rpm_limit=rate_limit.rpm_for_model(name)
    )
