"""Endpoint that checks whether a single reference exists in the external sources."""

from typing import Annotated

from fastapi import APIRouter, Depends

from backend.api.deps import get_reference_verification_service
from backend.schemas.reference import ParsedReference
from backend.schemas.verification import VerificationResult
from backend.services.reference_verification_service import ReferenceVerificationService

router = APIRouter(prefix="/references", tags=["references"])


@router.post("/verify")
async def verify_reference(
    reference: ParsedReference,
    service: Annotated[ReferenceVerificationService, Depends(get_reference_verification_service)],
) -> VerificationResult:
    # One reference per call: the sources are rate limited, so the frontend paces the requests.
    return await service.verify(reference)
