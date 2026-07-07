"""
app/core/database.py
====================
Async SQLite database initialisation and helpers.
All chat history persistence lives here.

Uses settings.sqlite_path (an absolute pathlib.Path) so the database
file is always created at the project root, regardless of the working
directory uvicorn is launched from.
"""

import aiosqlite
from app.core.config import settings


async def init_db() -> None:
    """Create the chat history table if it doesn't already exist."""
    # Ensure the parent directory exists (e.g., if SQLITE_DB_PATH is nested)
    settings.sqlite_path.parent.mkdir(parents=True, exist_ok=True)

    async with aiosqlite.connect(str(settings.sqlite_path)) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS chat_history (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                role      TEXT    NOT NULL CHECK(role IN ('user', 'assistant')),
                content   TEXT    NOT NULL,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        await db.commit()


async def save_message(role: str, content: str) -> None:
    """Persist a single chat message to the database."""
    async with aiosqlite.connect(str(settings.sqlite_path)) as db:
        await db.execute(
            "INSERT INTO chat_history (role, content) VALUES (?, ?)",
            (role, content),
        )
        await db.commit()


async def get_recent_history(limit: int = 20) -> list[dict]:
    """Return the last `limit` messages in chronological order."""
    async with aiosqlite.connect(str(settings.sqlite_path)) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT role, content, timestamp FROM chat_history ORDER BY id DESC LIMIT ?",
            (limit,),
        ) as cursor:
            rows = await cursor.fetchall()
    return [dict(row) for row in reversed(rows)]


async def clear_all_messages() -> None:
    """Wipe every row from the chat history table."""
    async with aiosqlite.connect(str(settings.sqlite_path)) as db:
        await db.execute("DELETE FROM chat_history")
        await db.commit()
