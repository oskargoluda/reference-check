"""Endpoint that extracts the references from an uploaded paper."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status

from backend.api.deps import get_reference_extraction_service
from backend.core.config import Settings, get_settings
from backend.core.exceptions import InvalidPdfError, ReferencesNotFoundError
from backend.schemas.reference import ExtractedReferences
from backend.services.reference_extraction_service import ReferenceExtractionService

router = APIRouter(prefix="/references", tags=["references"])


@router.post("/extract")
async def extract_references(
    file: UploadFile,
    service: Annotated[ReferenceExtractionService, Depends(get_reference_extraction_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ExtractedReferences:
    max_bytes = settings.max_upload_mb * 1024 * 1024
    # Read one byte past the limit so an oversized file is detected without loading all of it.
    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"The file exceeds the {settings.max_upload_mb} MB limit.",
        )

    try:
        references = await service.extract(content)
    except InvalidPdfError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    except ReferencesNotFoundError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc

    return ExtractedReferences(references=references)
