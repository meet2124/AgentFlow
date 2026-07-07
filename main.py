"""
AgentFlow — FastAPI Application Entry Point
===========================================
This module is responsible for:
  • Creating and configuring the FastAPI application instance
  • Registering all API routers (health, upload, chat)
  • Mounting the static-file directory so the browser SPA is served
  • Running async startup / shutdown logic via the lifespan context manager

Run with:
    python main.py
    # or:
    uvicorn main:app --reload --host 127.0.0.1 --port 8000

Interactive API docs: http://127.0.0.1:8000/docs
"""

import uvicorn
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.core.config import settings
from app.core.database import init_db

# ── Import all API routers ────────────────────────────────────────────────────
# Each router lives in its own file under app/api/ and uses APIRouter()
from app.api import health, upload, chat


# ── Lifespan: startup / shutdown hooks ───────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Code before `yield` runs once on startup.
    Code after  `yield` runs once on shutdown.
    """
    print("[START] AgentFlow starting ...")
    print(f"[PATH] Project root  : {settings.static_dir.parent.parent}")
    print(f"[PATH] SQLite DB     : {settings.sqlite_path}")
    print(f"[PATH] ChromaDB dir  : {settings.chroma_dir}")

    # Initialise SQLite (creates the table if it doesn't exist)
    await init_db()
    print("[OK] SQLite chat-history table ready.")

    # The embedding model is loaded at rag_service import time; log it here
    print(f"[LLM] Model: {settings.OLLAMA_MODEL} @ {settings.OLLAMA_BASE_URL}")

    yield  # ← application runs here

    print("[STOP] AgentFlow shutting down ...")


# ── Application factory ───────────────────────────────────────────────────────
app = FastAPI(
    title="AgentFlow RAG API",
    description=(
        "A local, privacy-first Retrieval-Augmented Generation engine. "
        "Upload PDFs and ask questions — your data never leaves your machine."
    ),
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── CORS middleware ───────────────────────────────────────────────────────────
# Wildcard origin (*) is intentional for a local-only development tool.
# NOTE: allow_credentials MUST be False when allow_origins=["*"] — browsers
# reject the combination per the CORS spec (it would silently fail otherwise).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── API Routers ───────────────────────────────────────────────────────────────
# All routers are prefixed with /api to avoid collisions with the SPA routes.
# Tags group them in the Swagger UI at /docs.
app.include_router(health.router, prefix="/api", tags=["Health"])
app.include_router(upload.router, prefix="/api", tags=["Upload"])
app.include_router(chat.router,   prefix="/api", tags=["Chat"])

# ── Static file mount (Frontend SPA) ─────────────────────────────────────────
# Serves everything under app/static/ at the /static URL prefix.
# index.html references:
#   /static/css/style.css  → app/static/css/style.css
#   /static/js/app.js      → app/static/js/app.js
# Uses the absolute path from settings so this works regardless of CWD.
app.mount(
    "/static",
    StaticFiles(directory=str(settings.static_dir), html=True),
    name="static",
)

@app.get("/")
async def serve_spa():
    """
    Serve the main index.html file for the SPA.
    Uses pathlib Path / operator — cross-platform, no `os` import needed.
    Returns a 404-safe FileResponse if index.html is missing.
    """
    index_path: Path = settings.static_dir / "index.html"
    if not index_path.is_file():
        raise HTTPException(status_code=404, detail="index.html not found in static directory.")
    return FileResponse(str(index_path))

# ── Uvicorn dev-server entry point ────────────────────────────────────────────
if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=True,
        log_level="info",
    )