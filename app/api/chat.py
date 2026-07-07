"""
app/api/chat.py
===============
Chat & history endpoints.

The route handler only knows about HTTP request/response shapes and
delegates all intelligence to the RAG service and database helpers.
No direct aiosqlite or ChromaDB usage here.
"""

import httpx
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.core.database import save_message, get_recent_history, clear_all_messages
from app.services import rag_service

router = APIRouter()


# ── Request / Response Schemas ────────────────────────────────────────────────

class ChatRequest(BaseModel):
    user_text: str = Field(..., min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    reply: str
    sources: list[str] = []


class HistoryItem(BaseModel):
    role: str
    content: str
    timestamp: str


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.post(
    "/chat",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Send a message to AgentFlow",
)
async def chat_endpoint(request: ChatRequest):
    """
    Accepts a user message, runs the full RAG pipeline via the service layer,
    persists both turns to SQLite, and returns the assistant reply with sources.
    """
    question = request.user_text.strip()
    print(f"[CHAT] User: {question[:80]}{'...' if len(question) > 80 else ''}")

    # Persist user message first so it's recorded even if the LLM fails
    await save_message("user", question)

    # Run the RAG pipeline — let specific exceptions surface as proper HTTP errors
    try:
        result = await rag_service.answer_question(question)

    except httpx.TimeoutException:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=(
                "Ollama did not respond in time. "
                "Make sure Ollama is running and the model is loaded."
            ),
        )
    except httpx.ConnectError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Cannot reach Ollama at the configured URL. "
                "Run `ollama serve` and try again."
            ),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"RAG pipeline error: {exc}",
        )

    answer = result["answer"]
    sources = result["sources"]

    # Persist assistant reply
    await save_message("assistant", answer)
    print(f"[CHAT] AgentFlow: {answer[:80]}{'...' if len(answer) > 80 else ''}")

    return ChatResponse(reply=answer, sources=sources)


@router.get(
    "/history",
    response_model=list[HistoryItem],
    summary="Retrieve recent chat history",
)
async def get_history(limit: int = 20):
    """Return the last N chat messages from the database in chronological order."""
    rows = await get_recent_history(limit=limit)
    return [
        HistoryItem(role=r["role"], content=r["content"], timestamp=r["timestamp"])
        for r in rows
    ]


@router.delete(
    "/history",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Clear all chat history",
)
async def clear_history():
    """
    Wipe the entire chat history table.
    Delegates to the database helper — no direct DB access in the route.
    """
    await clear_all_messages()
