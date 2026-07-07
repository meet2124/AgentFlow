# ⚡ AgentFlow — Local RAG Engine

> A production-ready, privacy-first Retrieval-Augmented Generation (RAG) application.  
> Upload PDF documents and chat with them using a locally-hosted LLM — **your data never leaves your machine.**

![Python](https://img.shields.io/badge/Python-3.11%2B-blue?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?logo=fastapi&logoColor=white)
![LangChain](https://img.shields.io/badge/LangChain-1.3-121212?logo=chainlink&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama-Local%20LLM-white?logo=ollama&logoColor=black)
![License](https://img.shields.io/badge/License-MIT-green)

---

## ✨ Features

| Feature | Details |
|---|---|
| 🔒 **100% Local** | Ollama runs the LLM on your machine. No cloud API calls. |
| 📄 **PDF Ingestion** | Upload PDFs — chunked, embedded, and persisted to ChromaDB. |
| 🔍 **Semantic Search** | `all-MiniLM-L6-v2` embeddings + cosine similarity retrieval. |
| 💬 **Chat Interface** | Markdown-rendered replies with cited source chunks. |
| 🛡️ **Robust API** | FastAPI with typed request/response, error handling, retry logic. |
| 🗄️ **Chat History** | Async SQLite persistence with full CRUD via REST endpoints. |
| 📡 **Health Monitoring** | Live Ollama connectivity status at `/api/health`. |

---

## 🏗️ Architecture

```
┌─────────────┐   PDF    ┌──────────────────┐   Chunks   ┌───────────────────┐
│   Browser   │ ──────▶  │  POST /api/upload│ ─────────▶ │   RAG Service     │
│  (app.js)   │          │  (upload.py)     │            │  rag_service.py   │
└─────────────┘          └──────────────────┘            └────────┬──────────┘
                                                                  │ embed()
                                                                  ▼
┌─────────────┐ Question ┌──────────────────┐  top-K    ┌───────────────────┐
│   Browser   │ ───────▶ │  POST /api/chat  │ ────────▶ │   ChromaDB        │
│  (app.js)   │          │  (chat.py)       │           │   (vector store)  │
└─────────────┘          └────────┬─────────┘           └───────────────────┘
                                  │ grounded prompt
                                  ▼
                         ┌────────────────┐
                         │  Ollama (LLM)  │  ← runs 100% locally
                         └────────────────┘
```

**Pipeline (step-by-step):**

1. **Ingest** — PDF → `PyPDFLoader` → `RecursiveCharacterTextSplitter` → `HuggingFaceEmbeddings` → ChromaDB
2. **Retrieve** — User query → embedding → cosine similarity → top-K chunks
3. **Generate** — Chunks + question → strict grounding prompt → Ollama → response
4. **Persist** — Both turns (user + assistant) saved to async SQLite

---

## 📁 Project Structure

```
AgentFlow/
├── .env.example              # ← Copy to .env and configure
├── .gitignore
├── requirements.txt
├── README.md
├── main.py                   # FastAPI app factory & entry point
└── app/
    ├── __init__.py
    ├── api/
    │   ├── __init__.py
    │   ├── chat.py           # POST /api/chat  ·  GET|DELETE /api/history
    │   ├── health.py         # GET  /api/health
    │   └── upload.py         # POST /api/upload
    ├── core/
    │   ├── __init__.py
    │   ├── config.py         # pydantic-settings (reads .env)
    │   └── database.py       # async SQLite helpers (aiosqlite)
    ├── services/
    │   ├── __init__.py
    │   └── rag_service.py    # PDF ingest · retrieval · Ollama call
    └── static/               # Frontend SPA (served at /)
        ├── index.html
        ├── css/style.css
        └── js/app.js
```

---

## 🚀 Quick Start

### Prerequisites

| Tool | Version | Install |
|---|---|---|
| Python | ≥ 3.11 | [python.org](https://python.org) |
| Ollama | latest | [ollama.com](https://ollama.com) |
| Git | any | [git-scm.com](https://git-scm.com) |
| C++ Build Tools *(Windows only)* | latest | [visualstudio.microsoft.com](https://visualstudio.microsoft.com/visual-cpp-build-tools/) — required for ChromaDB |

---

### 1 — Clone the repository

```bash
git clone https://github.com/your-username/AgentFlow.git
cd AgentFlow
```

### 2 — Create & activate a virtual environment

**Windows (PowerShell)**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS / Linux**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3 — Install Python dependencies

```bash
pip install -r requirements.txt
```

> ℹ️ The first run downloads the `all-MiniLM-L6-v2` sentence-transformer model (~90 MB). It is cached locally in `~/.cache/huggingface/` after the first download.

### 4 — Configure environment variables

```bash
# Copy the template (all defaults work for local development)
cp .env.example .env
```

Edit `.env` if you want to use a different model:

```ini
OLLAMA_MODEL=llama3.2       # ← change to any model you have pulled
OLLAMA_BASE_URL=http://localhost:11434
CHUNK_SIZE=500
TOP_K_RESULTS=3
OLLAMA_TIMEOUT=120
```

### 5 — Pull your Ollama model

```bash
ollama pull llama3.2
```

> Swap `llama3.2` for any model: `mistral`, `phi3`, `gemma2`, `deepseek-r1`, etc.  
> Remember to update `OLLAMA_MODEL` in `.env` to match.

### 6 — Start Ollama (in a separate terminal)

```bash
ollama serve
```

### 7 — Run AgentFlow

```bash
python main.py
```

Or directly with uvicorn:

```bash
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** in your browser. 🎉

---

## 📡 REST API Reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Server + Ollama connectivity status |
| `POST` | `/api/upload` | Upload & index a PDF (multipart/form-data) |
| `POST` | `/api/chat` | Send a message, receive RAG-grounded reply |
| `GET` | `/api/history` | Retrieve recent chat messages |
| `DELETE` | `/api/history` | Wipe all chat history |

**Interactive API docs:** http://127.0.0.1:8000/docs  
**ReDoc:** http://127.0.0.1:8000/redoc

---

## ⚙️ Configuration Reference

| Variable | Default | Description |
|---|---|---|
| `OLLAMA_MODEL` | `llama3.2` | Ollama model used for generation |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server URL |
| `OLLAMA_TIMEOUT` | `120` | Seconds before request timeout |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | HuggingFace embedding model |
| `CHROMA_PERSIST_DIR` | `./chroma_db` | ChromaDB storage location |
| `SQLITE_DB_PATH` | `./history.db` | SQLite chat history file |
| `CHUNK_SIZE` | `500` | Characters per text chunk |
| `CHUNK_OVERLAP` | `50` | Overlap between consecutive chunks |
| `TOP_K_RESULTS` | `3` | Chunks retrieved per query |
| `HOST` | `127.0.0.1` | Server bind address |
| `PORT` | `8000` | Server bind port |

---

## 🛠️ Troubleshooting

| Problem | Solution |
|---|---|
| **"Cannot reach Ollama"** | Run `ollama serve` in a separate terminal |
| **"Ollama timed out"** | Increase `OLLAMA_TIMEOUT` in `.env`, or use a smaller model (`phi3`, `gemma2:2b`) |
| **Empty / generic answers** | Make sure you uploaded a PDF before asking questions |
| **Slow first response** | First call loads the embedding model into memory — subsequent calls are instant |
| **Port already in use** | Change `PORT` in `.env` or kill the process using port 8000 |
| **ChromaDB install fails (Windows)** | Install [C++ Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/) first, then re-run `pip install chromadb` |
| **`Execution Policy` error (PowerShell)** | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` then re-activate venv |

---

## 📦 Tech Stack

| Layer | Technology |
|---|---|
| **Backend** | FastAPI · Uvicorn · Pydantic v2 · pydantic-settings |
| **AI / RAG** | LangChain 1.x · ChromaDB · HuggingFace Embeddings · Ollama |
| **Embeddings** | `all-MiniLM-L6-v2` via `sentence-transformers` |
| **Database** | aiosqlite (async SQLite) |
| **Reliability** | Tenacity (retry logic) · httpx (async HTTP) |
| **Frontend** | Vanilla JS · CSS3 |

---

## 🤝 Contributing

Pull requests are welcome! Please open an issue first to discuss what you would like to change.

1. Fork the repo
2. Create your feature branch: `git checkout -b feature/amazing-feature`
3. Commit your changes: `git commit -m 'Add amazing feature'`
4. Push to the branch: `git push origin feature/amazing-feature`
5. Open a Pull Request

---

## 📄 License

MIT © 2026 AgentFlow Contributors
