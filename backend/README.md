# Backend

FastAPI service for document upload, vector indexing, and RAG query.

## Modules

| Module | Purpose |
|--------|---------|
| `main.py` | HTTP routes, orchestration |
| `auth.py` | JWT + bcrypt |
| `rag.py` | Text extraction, chunking, embeddings |
| `retrieval.py` | Hybrid vector + BM25 search |
| `llm.py` | Prompt and answer generation |
| `citations.py` | Matches answer sentences to passages |
| `cache.py` | Redis query cache |

## Run with Docker

From repo root: `docker compose up --build`

## Run locally

```bash
uvicorn backend.app.main:app --reload --port 8000
```

See root `README.md` for environment variables.
