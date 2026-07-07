"""
app/services/rag_service.py
============================
The heart of AgentFlow — the RAG pipeline.

Responsibilities (fully decoupled from the API layer):
  1. Embed & ingest PDF documents into ChromaDB
  2. Retrieve semantically-relevant chunks for a query
  3. Build a strict grounding prompt
  4. Call Ollama asynchronously (with timeout + retry logic)
  5. Return the LLM response with cited source chunks

The API routes call only the public functions at the bottom of this
file; they never interact with ChromaDB or Ollama directly.
"""

import asyncio
import httpx
from pathlib import Path
from tenacity import retry, stop_after_attempt, wait_exponential

from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import Chroma
from langchain_huggingface import HuggingFaceEmbeddings

from app.core.config import settings


# ── Singleton embedding model (loaded once at import time) ───────────────────
print("[*] Loading sentence-transformer embedding model ...")
_embedding_func = HuggingFaceEmbeddings(model_name=settings.EMBEDDING_MODEL)
print(f"[OK] Embedding model '{settings.EMBEDDING_MODEL}' ready.")


# ── Internal helpers ─────────────────────────────────────────────────────────

def _get_vector_store() -> Chroma:
    """Return a handle to the persisted ChromaDB collection."""
    # Always uses the absolute, cross-platform path from settings
    return Chroma(
        persist_directory=str(settings.chroma_dir),
        embedding_function=_embedding_func,
    )


def _build_prompt(context: str, question: str) -> str:
    """
    Build a strict RAG prompt that forces the model to stay grounded
    in the retrieved context and never hallucinate.
    """
    return (
        "You are AgentFlow, a precise and helpful AI assistant. "
        "You MUST answer the user's question using ONLY the context provided below. "
        'If the answer cannot be determined from the context, respond with: '
        '"I couldn\'t find that information in the uploaded document."\n\n'
        "--- CONTEXT START ---\n"
        f"{context}\n"
        "--- CONTEXT END ---\n\n"
        f"User Question: {question}\n\n"
        "Answer (be concise, accurate, and use markdown formatting where helpful):"
    )


# ── Public API ───────────────────────────────────────────────────────────────

async def ingest_pdf(file_path: str) -> dict:
    """
    Load, chunk, embed, and persist a PDF into ChromaDB.

    Args:
        file_path: Absolute path to the saved PDF file.

    Returns:
        dict with ``chunks`` (int) and ``filename`` (str).

    Raises:
        ValueError: If the file is missing, empty, or unreadable.
        RuntimeError: If ChromaDB persistence fails.
    """
    path = Path(file_path).resolve()
    if not path.exists() or path.stat().st_size == 0:
        raise ValueError(f"File not found or empty: {file_path}")

    # Ensure the ChromaDB directory exists before writing
    settings.chroma_dir.mkdir(parents=True, exist_ok=True)

    # CPU-bound work runs in a thread pool so the event loop stays unblocked
    loop = asyncio.get_running_loop()

    def _load_and_split() -> list:
        loader = PyPDFLoader(str(path))
        docs = loader.load()
        if not docs:
            raise ValueError("The PDF appears to be empty or unreadable.")
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.CHUNK_SIZE,
            chunk_overlap=settings.CHUNK_OVERLAP,
        )
        return splitter.split_documents(docs)

    chunks = await loop.run_in_executor(None, _load_and_split)
    print(f"[PDF] Split '{path.name}' into {len(chunks)} chunks.")

    def _embed_and_persist() -> None:
        Chroma.from_documents(
            chunks,
            _embedding_func,
            persist_directory=str(settings.chroma_dir),
        )

    await loop.run_in_executor(None, _embed_and_persist)
    print(f"[DB] Persisted {len(chunks)} embeddings to ChromaDB at '{settings.chroma_dir}'.")

    return {"chunks": len(chunks), "filename": path.name}


async def retrieve_context(query: str) -> tuple[str, list[str]]:
    """
    Retrieve the top-K most relevant chunks from ChromaDB.

    Returns:
        Tuple of (joined_context_string, list_of_source_snippets).
    """
    loop = asyncio.get_running_loop()

    def _search() -> list:
        db = _get_vector_store()
        return db.similarity_search(query, k=settings.TOP_K_RESULTS)

    results = await loop.run_in_executor(None, _search)
    sources = [doc.page_content for doc in results]
    context = "\n\n".join(sources)
    return context, sources


@retry(
    stop=stop_after_attempt(2),
    wait=wait_exponential(multiplier=1, min=1, max=5),
    reraise=True,
)
async def call_ollama(prompt: str) -> str:
    """
    Call the local Ollama API asynchronously.

    Uses ``settings.OLLAMA_TIMEOUT`` seconds before giving up.
    Retried up to 2 times with exponential back-off via tenacity.

    Raises:
        httpx.TimeoutException: If Ollama doesn't respond in time.
        httpx.HTTPStatusError: On non-2xx responses.
        RuntimeError: If the response payload is malformed.
    """
    async with httpx.AsyncClient(timeout=settings.OLLAMA_TIMEOUT) as client:
        response = await client.post(
            f"{settings.OLLAMA_BASE_URL}/api/generate",
            json={
                "model": settings.OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
            },
        )
        response.raise_for_status()
        data = response.json()

    if "response" not in data:
        raise RuntimeError(f"Unexpected Ollama payload: {data}")

    return data["response"].strip()


async def answer_question(question: str) -> dict:
    """
    Full RAG pipeline: retrieve → prompt → generate.

    Args:
        question: The user's natural-language question.

    Returns:
        dict with ``answer`` (str) and ``sources`` (list[str]).
    """
    context, sources = await retrieve_context(question)
    prompt = _build_prompt(context, question)
    answer = await call_ollama(prompt)
    return {"answer": answer, "sources": sources}
