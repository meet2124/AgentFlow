"""
app/api/health.py
=================
Health-check endpoint — useful for monitoring and smoke tests.
"""

import httpx
from fastapi import APIRouter
from app.core.config import settings

router = APIRouter()


@router.get("/health", summary="Health Check")
async def health_check():
    """
    Returns the status of the API and the upstream Ollama service.
    """
    ollama_status = "unreachable"
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(f"{settings.OLLAMA_BASE_URL}/api/tags")
            if r.status_code == 200:
                ollama_status = "online"
    except Exception:
        pass

    return {
        "api": "online",
        "ollama": ollama_status,
        "model": settings.OLLAMA_MODEL,
        "embedding_model": settings.EMBEDDING_MODEL,
    }
