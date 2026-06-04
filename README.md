# DocQuery — RAG Document Q&A

A full-stack Retrieval-Augmented Generation (RAG) web app: upload PDF/text files, ask questions, and get AI answers **grounded in your documents** with source citations.

## Features

- **Auth** — JWT signup/login with per-user document isolation
- **Upload** — PDF & TXT ingestion, chunking, embedding (`all-MiniLM-L6-v2`)
- **Vector search** — PostgreSQL + pgvector (Docker) or FAISS (local dev/tests)
- **Q&A** — OpenAI-powered answers with retrieved source excerpts
- **Cache** — Redis query cache (graceful fallback if unavailable)
- **UI** — React + TypeScript chat interface with source cards

## Quick start (Docker — recommended)

No local `.venv` required — dependencies run inside containers.

```bash
# Optional: create .env from example
cp backend/.env.example .env
# Set OPENAI_API_KEY in .env for full LLM answers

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
# export OPENAI_API_KEY=sk-...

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
pytest backend/tests/test_api.py -v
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
| LLM | OpenAI (optional) |
| Frontend | React, TypeScript, Vite |

## Environment variables

| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | SQLAlchemy connection string |
| `SECRET_KEY` | JWT signing secret |
| `OPENAI_API_KEY` | OpenAI API key (optional) |
| `REDIS_URL` | Redis connection (default `redis://localhost:6379/0`) |
| `USE_PG_VECTOR` | `1` for pgvector, `0` for FAISS fallback |
| `CORS_ORIGINS` | Comma-separated allowed origins |

## Project structure

```
RAG_HW/
├── backend/app/       # FastAPI application
│   ├── main.py        # Routes
│   ├── rag.py         # Chunking & embeddings
│   ├── retrieval.py   # Vector search
│   ├── llm.py         # OpenAI integration
│   └── ...
├── frontend/src/      # React SPA
├── docs/              # System design & achievements
└── docker-compose.yml # Full stack
```
