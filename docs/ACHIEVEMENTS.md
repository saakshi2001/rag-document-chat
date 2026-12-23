# Achievements, Future Work & Scalability Fit

## What was achieved

### Core requirements (problem statement)

- **Upload PDF/text** — validated file types, size limits, text extraction, chunking
- **Ask questions** — natural-language query endpoint with document scoping
- **Grounded AI answers** — retrieval-augmented generation with top-k semantic search
- **Personalized interface** — JWT signup/login; users only see their own documents

### Tech stack requirements

| Requirement | Status |
|-------------|--------|
| Postgres | ✅ Primary store + pgvector embeddings in Docker |
| Redis | ✅ Query result cache with graceful fallback |
| JS/TypeScript frontend | ✅ React + TypeScript + Vite |
| FastAPI | ✅ REST API with OpenAPI docs |

### Key Technical Enhancements

- **Source citations** — answers include filename, excerpt, and similarity score
- **Modular backend** — separate modules for retrieval, LLM, cache, auth, RAG
- **Full Docker stack** — Postgres, Redis, backend, frontend (nginx)
- **Health checks** — `/health` + Docker healthchecks
- **Document lifecycle** — list, upload, delete
- **Measured accuracy** — 92% on 50 held-out questions with a free 3B model ([method](../eval/README.md))
- **Hybrid search** — vectors plus BM25 keywords
- **54 unit tests** — auth, upload, chunking, retrieval, citations, cache, isolation
- **Error boundaries** — resilient React UI
- **Clean UI/UX** — chat thread, source cards, empty states, health indicator

---

## What I might add next

### Near-term (1–2 weeks)

1. **Streaming answers** — SSE/WebSocket for token-by-token LLM output
2. **Async ingest** — background workers for large PDFs; upload returns job ID
3. **Alembic migrations** — replace `create_all` for production schema management
4. **Rate limiting** — Redis-backed per-user quotas on `/query`
5. **Conversation history** — persist chat sessions in Postgres

### Medium-term

7. **Re-ranking** — cross-encoder reranker on top-k candidates
8. **Better PDF parsing** — pdfplumber or unstructured.io for tables/layout
9. **E2E tests** — Playwright against Docker Compose stack
10. **CI/CD** — GitHub Actions for pytest + docker build

### Long-term / production

11. **Object storage** — S3/GCS for raw uploads
12. **Dedicated vector DB** — Pinecone/Milvus when corpus exceeds pgvector comfort zone
13. **Multi-modal** — image/chart extraction from PDFs
14. **Admin dashboard** — usage analytics, user management

---

## Thoughts on scalability and fit

### What scales well today

- **Stateless API** — FastAPI replicas can scale horizontally; JWT avoids server-side sessions
- **Postgres + pgvector** — good fit up to ~millions of chunks with proper indexing (HNSW)
- **Redis cache** — dramatically reduces repeated query cost (same question + scope)
- **Embedding on ingest** — query path only embeds the question (cheap vs re-embedding corpus)

### Current limits

- **Synchronous upload** — large files block the request; should be async
- **Single embedding model in-process** — memory-bound; needs worker pool at scale
- **Keyword search in-process** — reads all of a user's chunks per question; fine for thousands, not millions
- **Whole-document questions** — "summarise this file" only sees the 8 best-matching passages
- **No follow-up questions** — each question is answered on its own

### Fit for the use case

This architecture is a **strong MVP**:

- Demonstrates understanding of RAG (retrieve → augment → generate)
- Uses the requested stack meaningfully (Postgres isn’t just metadata — it holds vectors)
- Shows path to production via documented scaling strategies
- UI is usable without being over-engineered

For a real production deployment serving thousands of users, I would prioritize: async ingest queue, managed Postgres, Redis cluster, and LLM response streaming — all compatible with this codebase’s module boundaries without a rewrite.

---

## Demo script

1. `docker compose up --build`
2. Open `http://localhost:3000`
3. Create account → Upload a `.txt` or `.pdf`
4. Go to Chat → Ask a question about the content
5. Review answer + source citations

Needs Ollama running with `qwen2.5:3b`. Without an LLM, the app still works — it returns the most relevant excerpt as a fallback.
