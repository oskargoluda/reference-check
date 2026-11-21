"""Endpoint that checks whether a single reference exists in the external sources."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.api.deps import get_reference_verification_service
from backend.clients.sources.crossref import CrossrefSource
from backend.schemas.reference import ParsedReference
from backend.schemas.verification import VerificationResult
from backend.services.reference_verification_service import ReferenceVerificationService

router = APIRouter(prefix="/references", tags=["references"])

# It recovers the title and DOI that the other sources search by, so it is never left out.
_REQUIRED_SOURCE = CrossrefSource.name


@router.post("/verify")
async def verify_reference(
    reference: ParsedReference,
    service: Annotated[ReferenceVerificationService, Depends(get_reference_verification_service)],
    sources: Annotated[
        list[str] | None,
        Query(alias="source", description="Check only these sources; omit for all of them."),
    ] = None,
) -> VerificationResult:
    # One reference per call: the sources are rate limited, so the frontend paces the requests.
    if sources is None:
        return await service.verify(reference)
    unknown = sorted(set(sources) - set(service.source_names))
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown source: {', '.join(unknown)}.")
    return await service.verify(reference, only={*sources, _REQUIRED_SOURCE})
