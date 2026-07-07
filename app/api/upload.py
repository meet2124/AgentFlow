"""
app/api/upload.py
=================
PDF upload endpoint.

Validates the incoming file (MIME type, size, non-empty), saves it to
a temporary staging directory, then delegates all RAG ingestion work
to the service layer.  The route handler knows nothing about ChromaDB.
"""

from pathlib import Path

from fastapi import APIRouter, UploadFile, File, HTTPException, status
from pydantic import BaseModel

from app.core.config import settings
from app.services import rag_service

router = APIRouter()

# Use the absolute path from settings so it works on Windows & Linux
UPLOAD_DIR: Path = settings.upload_dir
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

MAX_FILE_SIZE_MB = 50
ALLOWED_CONTENT_TYPE = "application/pdf"


class UploadResponse(BaseModel):
    message: str
    filename: str
    chunks: int


@router.post(
    "/upload",
    response_model=UploadResponse,
    status_code=status.HTTP_200_OK,
    summary="Upload & Process a PDF",
)
async def upload_pdf(file: UploadFile = File(...)):
    """
    Accepts a PDF file, validates it, saves it temporarily to
    ``settings.upload_dir``, then delegates chunking, embedding, and
    ChromaDB persistence to the RAG service layer.
    """
    # ── MIME-type validation ─────────────────────────────────────────────────
    if file.content_type != ALLOWED_CONTENT_TYPE:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Only PDF files are accepted. Received: {file.content_type}",
        )

    # ── Read into memory to validate size ────────────────────────────────────
    contents = await file.read()
    size_mb = len(contents) / (1024 * 1024)

    if size_mb > MAX_FILE_SIZE_MB:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File too large ({size_mb:.1f} MB). Maximum: {MAX_FILE_SIZE_MB} MB.",
        )
    if not contents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    # ── Sanitise filename & build temp path ──────────────────────────────────
    # Path(file.filename).name strips any directory traversal attempts
    safe_name = Path(file.filename).name
    temp_path = UPLOAD_DIR / f"temp_{safe_name}"

    try:
        temp_path.write_bytes(contents)
        print(f"[IN] Saved upload to '{temp_path}' ({size_mb:.2f} MB)")

        # ── Delegate to RAG service ──────────────────────────────────────────
        result = await rag_service.ingest_pdf(str(temp_path))

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process document: {exc}",
        )
    finally:
        # Always clean up the staging file, even on failure
        if temp_path.exists():
            temp_path.unlink()

    return UploadResponse(
        message=f"'{safe_name}' processed and memorised successfully!",
        filename=safe_name,
        chunks=result["chunks"],
    )
