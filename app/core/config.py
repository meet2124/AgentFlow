"""
app/core/config.py
==================
Centralised settings loaded from .env via pydantic-settings.

The .env file is resolved relative to the project root (two levels
above this file: app/core/config.py → app/ → project root).
This makes it work regardless of which directory uvicorn is launched from.

Import `settings` anywhere; never hard-code values.
"""

from pathlib import Path
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

# Absolute path to the project root (d:/AgentFlow or /srv/agentflow, etc.)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Always locate .env at the project root, not the shell's CWD
        env_file=str(_PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── Ollama ──────────────────────────────────────────────────────────────
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"
    OLLAMA_TIMEOUT: int = 120

    # ── Embeddings ───────────────────────────────────────────────────────────
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"

    # ── ChromaDB (resolved to absolute path at property access time) ─────────
    CHROMA_PERSIST_DIR: str = "chroma_db"   # relative → resolved below

    # ── SQLite (same pattern) ────────────────────────────────────────────────
    SQLITE_DB_PATH: str = "history.db"      # relative → resolved below

    # ── Server ───────────────────────────────────────────────────────────────
    HOST: str = "127.0.0.1"
    PORT: int = 8000

    # ── RAG ──────────────────────────────────────────────────────────────────
    CHUNK_SIZE: int = 500
    CHUNK_OVERLAP: int = 50
    TOP_K_RESULTS: int = 3

    # ── Resolved absolute paths (computed properties) ────────────────────────
    @property
    def chroma_dir(self) -> Path:
        """
        Absolute path to the ChromaDB storage directory.
        Handles both absolute values supplied in .env and relative ones
        (relative values are anchored to the project root).
        """
        p = Path(self.CHROMA_PERSIST_DIR)
        return p if p.is_absolute() else _PROJECT_ROOT / p

    @property
    def sqlite_path(self) -> Path:
        """
        Absolute path to the SQLite database file.
        Same resolution strategy as chroma_dir.
        """
        p = Path(self.SQLITE_DB_PATH)
        return p if p.is_absolute() else _PROJECT_ROOT / p

    @property
    def upload_dir(self) -> Path:
        """Absolute path to the temporary upload staging directory."""
        return _PROJECT_ROOT / "uploads"

    @property
    def static_dir(self) -> Path:
        """Absolute path to the frontend static-file directory."""
        return _PROJECT_ROOT / "app" / "static"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings: Settings = get_settings()
