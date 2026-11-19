"""Endpoint in which the LLM searches the web for a single reference."""

from typing import Annotated

from fastapi import APIRouter, Depends

from backend.api.deps import get_llm_reference_check_service
from backend.schemas.llm_check import LlmCheckResult
from backend.schemas.reference import Reference
from backend.services.llm_reference_check_service import LlmReferenceCheckService

router = APIRouter(prefix="/references", tags=["references"])


@router.post("/llm-check")
async def llm_check_reference(
    reference: Reference,
    service: Annotated[LlmReferenceCheckService, Depends(get_llm_reference_check_service)],
) -> LlmCheckResult:
    # One reference per call: a local LLM answers slowly, so the frontend sends them one by one.
    return await service.check(reference)
