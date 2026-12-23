# DocQuery — RAG Document Q&A

A full-stack Retrieval-Augmented Generation (RAG) web app: upload PDF/text files, ask questions, and get AI answers **grounded in your documents** with source citations.

## Accuracy

**46 of 50 held-out questions answered correctly (92%, 95% CI 81-97%)** with a free 3B model running on a laptop, up from 42 of 50 (84%) for the first version of the app with the same model.

| Question type | First version | Now |
|---|---|---|
| Single fact | 18/20 | 20/20 |
| Near miss (a similar value sits in a sibling document) | 6/10 | 8/10 |
| Several facts or arithmetic | 5/6 | 5/6 |
| Needs two documents | 4/4 | 4/4 |
| Not in the documents (must decline) | 9/10 | 9/10 |

Method, limits and how to reproduce it: **[eval/README.md](eval/README.md)**

## Features

- **Auth** — JWT signup/login with per-user document isolation
- **Upload** — PDF & TXT ingestion, chunking, embedding (`all-MiniLM-L6-v2`)
- **Hybrid search** — vector similarity plus BM25 keywords; PostgreSQL + pgvector (Docker) or SQLite (local dev/tests)
- **Q&A** — answers from a free local model (Ollama), or any OpenAI-compatible provider
- **Citations** — each sentence links to the passage and page that support it; the app says so when the answer is not in your files
- **Cache** — Redis query cache (graceful fallback if unavailable)
- **UI** — React + TypeScript chat interface with source cards

## Free LLM

```bash
brew install ollama          # or see ollama.com
ollama serve
ollama pull qwen2.5:3b       # 1.9 GB
```

No account or key is needed and documents stay on your machine. To use another provider, set `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY`.

## Quick start (Docker — recommended)

No local `.venv` required — dependencies run inside containers.

```bash
# Optional: create .env from example
cp backend/.env.example .env
# The default uses Ollama on the host; edit .env for another provider

docker compose up --build
```

| Service  | URL |
|----------|-----|
| Frontend | http://localhost:3000 |
| API      | http://localhost:8000 |
| API docs | http://localhost:8000/docs |

## Local development

You can delete `.venv` anytime if you use Docker only. For local backend dev, either recreate a venv or install deps with your system Python:

```bash
pip3 install -r backend/requirements.txt
```

### Backend (optional venv)

```bash
# Optional: python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt

export DATABASE_URL=sqlite:///./data/dev.db
export SECRET_KEY=dev-secret-key
export USE_PG_VECTOR=0
# Ollama at localhost:11434 is used by default

uvicorn backend.app.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev   # http://localhost:3000
```

### Tests

```bash
pytest
```

## Architecture

See **[docs/SYSTEM_DESIGN.md](docs/SYSTEM_DESIGN.md)** for:

- Component diagram & data flow
- Data model
- Scalability beyond local deployment
- API reference

See **[docs/ACHIEVEMENTS.md](docs/ACHIEVEMENTS.md)** for:

- What was built vs future enhancements
- Scalability assessment

## Tech stack

| Layer | Technology |
|-------|------------|
| API | FastAPI |
| DB | PostgreSQL + pgvector |
| Cache | Redis |
| Embeddings | sentence-transformers |
| LLM | Qwen2.5 3B in Ollama by default; any OpenAI-compatible API |
| Frontend | React, TypeScript, Vite |

## Environment variables

| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | SQLAlchemy connection string |
| `SECRET_KEY` | JWT signing secret |
| `LLM_BASE_URL` | OpenAI-compatible API (default: local Ollama; empty turns the LLM off) |
| `LLM_MODEL` | Model name (default `qwen2.5:3b`) |
| `LLM_API_KEY` | Key for a hosted provider (not needed for Ollama) |
| `RETRIEVAL_TOP_K` | Passages given to the model (default 8) |
| `REDIS_URL` | Redis connection (default `redis://localhost:6379/0`) |
| `USE_PG_VECTOR` | `1` for pgvector, `0` for in-process search on SQLite |
| `CORS_ORIGINS` | Comma-separated allowed origins |

## Project structure

```
RAG_HW/
├── backend/app/       # FastAPI application
│   ├── main.py        # Routes
│   ├── rag.py         # Chunking & embeddings
│   ├── retrieval.py   # Hybrid vector + keyword search
│   ├── llm.py         # Prompt and LLM provider
│   ├── citations.py   # Matches answer sentences to passages
│   └── ...
├── frontend/src/      # React SPA
├── eval/              # Accuracy test: documents, questions, scoring
├── docs/              # System design & achievements
└── docker-compose.yml # Full stack
```
