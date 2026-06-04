# RAG Document Q&A — System Design

## 1. Problem statement

Create a web app where a user can upload a PDF/text file, ask questions about it, and receive AI-generated answers grounded in the uploaded document.

---

## 2. High-level architecture

```mermaid
flowchart TB
    subgraph Client
        UI[React + TypeScript SPA]
    end

    subgraph API["FastAPI Backend"]
        Auth[JWT Auth]
        Upload[Upload / Ingest]
        Query[Query / RAG]
        LLM[LLM Service]
    end

    subgraph Data
        PG[(PostgreSQL + pgvector)]
        Redis[(Redis Cache)]
    end

    subgraph External
        OpenAI[OpenAI API]
    end

    UI -->|REST JSON| Auth
    UI --> Upload
    UI --> Query
    Upload --> PG
    Upload --> Embed[Sentence Transformers]
    Embed --> PG
    Query --> Redis
    Query --> PG
    Query --> LLM
    LLM --> OpenAI
```

### Separation of concerns

| Layer | Responsibility |
|-------|----------------|
| **Frontend** | Auth UX, file upload, chat UI, source display, error boundaries |
| **API (FastAPI)** | Validation, auth, orchestration, caching |
| **Retrieval (`retrieval.py`)** | Vector search, user/document scoping |
| **LLM (`llm.py`)** | Prompt construction, OpenAI calls, fallback answers |
| **RAG (`rag.py`)** | Text extraction, chunking, embedding |
| **Data** | Postgres for metadata + vectors; Redis for query cache |

This keeps the frontend thin (no business logic) and the backend modular for independent scaling and testing.

---

## 3. Data flow

### Upload pipeline

1. User uploads PDF/TXT via `POST /upload`
2. Backend validates type/size, extracts text (PyPDF2 for PDF)
3. Text is split into overlapping chunks (~500 tokens, 50 overlap)
4. Chunks stored in `document_chunks`; embeddings computed via `all-MiniLM-L6-v2` (384-dim)
5. Embeddings stored in **pgvector** column for cosine/L2 search

### Query pipeline (RAG)

1. User sends question via `POST /query`
2. Check **Redis cache** (key = user + document scope + query hash)
3. Embed query → retrieve top-5 chunks via pgvector `<->` operator
4. Filter by `owner_id` (and optional `document_id`) for multi-tenancy
5. Build context prompt → call **OpenAI** (or return excerpt fallback)
6. Return answer + **source citations** (filename, excerpt, score)
7. Cache result (TTL 5 min)

---

## 4. Data model

```
users
  id, email, hashed_password, created_at

documents
  id, owner_id → users, filename, created_at

document_chunks
  id, document_id → documents, content, embedding vector(384)
```

Indexes: email (unique), foreign keys, pgvector index on `embedding` (can add `ivfflat` / `hnsw` at scale).

---

## 5. Technology choices

| Component | Choice | Rationale |
|-----------|--------|-----------|
| API | FastAPI | Async-ready, OpenAPI docs, Pydantic validation |
| DB | PostgreSQL + pgvector | ACID, relational metadata, native vector search |
| Cache | Redis | Sub-ms lookups for repeated queries |
| Embeddings | sentence-transformers | Open-source, runs on CPU, no external API for ingest |
| LLM | OpenAI GPT-3.5/4 | Strong generation; optional via env var |
| Frontend | React + TypeScript + Vite | Typed API client, fast dev/build |

**Dev fallback:** SQLite + in-memory FAISS (used in unit tests when Postgres unavailable).

---

## 6. Security & multi-tenancy

- **JWT** bearer tokens (24h expiry); bcrypt password hashing
- All document/query operations scoped by `owner_id`
- File type whitelist (`.pdf`, `.txt`), 50 MB limit
- CORS configurable via `CORS_ORIGINS`
- Secrets via environment variables (never committed)

---

## 7. Scalability — beyond a local app

### Current state (single-node)

Docker Compose runs Postgres, Redis, backend, and frontend on one machine. Suitable for demos and moderate load.

### Horizontal scaling path

```mermaid
flowchart LR
    LB[Load Balancer]
    B1[API Replica 1]
    B2[API Replica 2]
    PG[(Postgres Primary)]
    PG_R[(Read Replica)]
    Redis[(Redis Cluster)]
    S3[(Object Storage)]
    Worker[Ingest Workers]

    LB --> B1
    LB --> B2
    B1 --> PG
    B2 --> PG
    B1 --> Redis
    B2 --> Redis
    Worker --> S3
    Worker --> PG
```

| Bottleneck | Scale strategy |
|------------|----------------|
| **API** | Stateless FastAPI replicas behind ALB/nginx; sticky sessions not required (JWT) |
| **Ingest** | Move upload processing to **async workers** (Celery/RQ/SQS); store raw files in S3 |
| **Embeddings** | Dedicated GPU worker pool or managed embedding API |
| **Vector search** | pgvector HNSW indexes; or migrate to Pinecone/Milvus/Qdrant for billion-scale |
| **Postgres** | Read replicas for document listing; connection pooling (PgBouncer) |
| **Redis** | Redis Cluster for cache; add rate limiting and session store |
| **LLM** | Queue + streaming; cache frequent Q&A; consider self-hosted models |

### Why pgvector first?

- Keeps vectors and metadata in one transactional store
- Simpler ops for MVP/interview scope
- Easy migration path to dedicated vector DB when QPS or corpus size demands it

---

## 8. Observability & reliability

- Structured request logging with UUID + latency
- `GET /health` checks Postgres and Redis
- Error boundaries in React prevent white-screen failures
- Graceful Redis degradation (cache skipped if unavailable)

**Production additions:** Prometheus metrics, distributed tracing (OpenTelemetry), centralized logs, circuit breakers on OpenAI calls.

---

## 9. API surface

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/health` | No | Service health |
| POST | `/signup` | No | Register |
| POST | `/login` | No | Login (OAuth2 form) |
| POST | `/upload` | Yes | Upload & index document |
| GET | `/documents` | Yes | List user documents |
| DELETE | `/documents/{id}` | Yes | Delete document |
| POST | `/query` | Yes | RAG Q&A with sources |

Interactive docs: `http://localhost:8000/docs`

---

## 10. Deployment

```bash
# Full stack
docker compose up --build

# Frontend: http://localhost:3000
# Backend:  http://localhost:8000
# Postgres: localhost:5432
# Redis:    localhost:6379
```

Set `OPENAI_API_KEY` and `SECRET_KEY` in `.env` or shell environment for production use.
