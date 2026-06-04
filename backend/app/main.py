import os
import hashlib
import json
import logging
import uuid
from datetime import datetime

from fastapi import FastAPI, Depends, UploadFile, File, HTTPException, Form, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text, func
from sqlalchemy.orm import Session

from . import db, models, auth, rag, schemas, cache, llm, retrieval

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("rag_backend")

app = FastAPI(
    title="RAG Document Q&A API",
    description="Upload documents and ask questions grounded in your files.",
    version="1.0.0",
)

USE_PG_VECTOR = os.environ.get("USE_PG_VECTOR", "1") in ("1", "true", "True") and "postgres" in os.environ.get("DATABASE_URL", "")


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    start_time = datetime.utcnow()
    response = await call_next(request)
    duration = (datetime.utcnow() - start_time).total_seconds()
    logger.info(
        "request_id=%s method=%s path=%s status=%s duration=%.3fs",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        duration,
    )
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    if "postgres" in os.environ.get("DATABASE_URL", ""):
        try:
            with db.engine.begin() as conn:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        except Exception as exc:
            logger.warning("Could not create pgvector extension: %s", exc)
    db.Base.metadata.create_all(bind=db.engine)


def _chunk_to_source(chunk: retrieval.RetrievedChunk) -> schemas.SourceCitation:
    excerpt = chunk.content[:320]
    if len(chunk.content) > 320:
        excerpt += "..."
    return schemas.SourceCitation(
        chunk_id=chunk.chunk_id,
        document_id=chunk.document_id,
        filename=chunk.filename,
        excerpt=excerpt,
        score=chunk.score,
    )


@app.get("/health", response_model=schemas.HealthResponse)
def health(db_session: Session = Depends(db.get_db)):
    db_ok = True
    try:
        db_session.execute(text("SELECT 1"))
    except Exception:
        db_ok = False
    redis_ok = cache.ping_redis()
    status = "healthy" if db_ok else "unhealthy"
    return schemas.HealthResponse(status=status, database=db_ok, redis=redis_ok)


@app.post("/signup", response_model=schemas.Token)
def signup(u: schemas.UserCreate, db_session: Session = Depends(db.get_db), request: Request = None):
    request_id = getattr(request.state, "request_id", "unknown") if request else "unknown"
    existing = db_session.query(models.User).filter(models.User.email == u.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    user = models.User(email=u.email, hashed_password=auth.get_password_hash(u.password))
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    logger.info("request_id=%s signup user_id=%s", request_id, user.id)
    return {"access_token": auth.create_access_token({"sub": str(user.id)})}


@app.post("/login", response_model=schemas.Token)
def login(
    username: str = Form(...),
    password: str = Form(...),
    db_session: Session = Depends(db.get_db),
    request: Request = None,
):
    request_id = getattr(request.state, "request_id", "unknown") if request else "unknown"
    user = db_session.query(models.User).filter(models.User.email == username).first()
    if not user or not auth.verify_password(password, user.hashed_password):
        logger.warning("request_id=%s login failed for %s", request_id, username)
        raise HTTPException(status_code=401, detail="Invalid credentials")

    logger.info("request_id=%s login user_id=%s", request_id, user.id)
    return {"access_token": auth.create_access_token({"sub": str(user.id)})}


@app.post("/upload", response_model=schemas.UploadResponse)
def upload_file(
    file: UploadFile = File(...),
    current_user: models.User = Depends(auth.get_current_user),
    db_session: Session = Depends(db.get_db),
    request: Request = None,
):
    request_id = getattr(request.state, "request_id", "unknown") if request else "unknown"
    suffix = os.path.splitext(file.filename)[1].lower()
    if suffix not in {".pdf", ".txt"}:
        raise HTTPException(status_code=400, detail=f"Only PDF and TXT files allowed. Got: {suffix}")

    max_size = 50 * 1024 * 1024
    file.file.seek(0, 2)
    file_size = file.file.tell()
    file.file.seek(0)
    if file_size > max_size:
        raise HTTPException(status_code=400, detail="File too large. Max 50MB allowed.")
    if file_size == 0:
        raise HTTPException(status_code=400, detail="File is empty.")

    tmp = f"/tmp/upload_{current_user.id}_{uuid.uuid4().hex}{suffix}"
    try:
        with open(tmp, "wb") as handle:
            handle.write(file.file.read())

        if suffix == ".pdf":
            extracted = rag.extract_text_from_pdf(tmp)
        else:
            with open(tmp, "r", encoding="utf-8", errors="ignore") as handle:
                extracted = handle.read()

        if not extracted.strip():
            raise HTTPException(status_code=400, detail="Could not extract text from file.")

        chunks = rag.chunk_text(extracted)
        doc = models.Document(owner_id=current_user.id, filename=file.filename)
        db_session.add(doc)
        db_session.commit()
        db_session.refresh(doc)

        chunk_objs = []
        chunk_ids = []
        for content in chunks:
            chunk = models.DocumentChunk(document_id=doc.id, content=content)
            db_session.add(chunk)
            db_session.commit()
            db_session.refresh(chunk)
            chunk_objs.append(chunk)
            chunk_ids.append(chunk.id)

        if USE_PG_VECTOR:
            embeddings = rag.embed_texts([c.content for c in chunk_objs])
            for chunk, emb in zip(chunk_objs, embeddings):
                try:
                    chunk.embedding = emb.tolist()
                except Exception:
                    chunk.embedding = json.dumps(emb.tolist())
                db_session.add(chunk)
            db_session.commit()
        else:
            rag.add_chunks_to_index([c.content for c in chunk_objs], chunk_ids)

        logger.info(
            "request_id=%s upload doc_id=%s chunks=%s user_id=%s",
            request_id,
            doc.id,
            len(chunk_objs),
            current_user.id,
        )
        return {"document_id": doc.id, "chunk_count": len(chunk_objs)}
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


@app.get("/documents", response_model=list[schemas.DocumentSummary])
def list_documents(
    current_user: models.User = Depends(auth.get_current_user),
    db_session: Session = Depends(db.get_db),
):
    rows = (
        db_session.query(
            models.Document,
            func.count(models.DocumentChunk.id).label("chunk_count"),
        )
        .outerjoin(models.DocumentChunk, models.DocumentChunk.document_id == models.Document.id)
        .filter(models.Document.owner_id == current_user.id)
        .group_by(models.Document.id)
        .order_by(models.Document.created_at.desc())
        .all()
    )
    return [
        schemas.DocumentSummary(
            id=doc.id,
            filename=doc.filename,
            created_at=doc.created_at,
            chunk_count=chunk_count,
        )
        for doc, chunk_count in rows
    ]


@app.delete("/documents/{document_id}")
def delete_document(
    document_id: int,
    current_user: models.User = Depends(auth.get_current_user),
    db_session: Session = Depends(db.get_db),
):
    doc = (
        db_session.query(models.Document)
        .filter(models.Document.id == document_id, models.Document.owner_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    db_session.query(models.DocumentChunk).filter(
        models.DocumentChunk.document_id == document_id
    ).delete()
    db_session.delete(doc)
    db_session.commit()
    return {"status": "deleted", "document_id": document_id}


@app.post("/query", response_model=schemas.QueryResponse)
def query(
    req: schemas.QueryRequest,
    current_user: models.User = Depends(auth.get_current_user),
    db_session: Session = Depends(db.get_db),
    request: Request = None,
):
    request_id = getattr(request.state, "request_id", "unknown") if request else "unknown"
    document_ids = req.resolved_document_ids()
    scope = "all" if not document_ids else ",".join(str(doc_id) for doc_id in document_ids)
    cache_key = (
        f"query:{current_user.id}:{scope}:"
        f"{hashlib.sha256(req.query.encode()).hexdigest()}"
    )
    cached = cache.get_cached(cache_key)
    if cached:
        logger.info("request_id=%s cache hit", request_id)
        return schemas.QueryResponse(
            answer=cached["answer"],
            sources=[schemas.SourceCitation(**s) for s in cached.get("sources", [])],
        )

    retrieved = retrieval.retrieve_chunks(
        db_session,
        owner_id=current_user.id,
        query=req.query,
        document_ids=document_ids,
    )
    if not retrieved and not USE_PG_VECTOR and rag._index is None:
        raise HTTPException(status_code=400, detail="No documents indexed yet")

    sources = [_chunk_to_source(chunk) for chunk in retrieved]
    context = "\n\n".join(chunk.content for chunk in retrieved)
    answer = llm.generate_answer(req.query, context)
    if answer is None:
        answer = llm.fallback_answer(req.query, [chunk.content for chunk in retrieved])

    payload = {
        "answer": answer,
        "sources": [
            {
                "chunk_id": source.chunk_id,
                "document_id": source.document_id,
                "filename": source.filename,
                "excerpt": source.excerpt,
                "score": source.score,
            }
            for source in sources
        ],
    }
    cache.set_cached(cache_key, payload, ttl=300)
    logger.info("request_id=%s query completed sources=%s", request_id, len(sources))
    return schemas.QueryResponse(answer=answer, sources=sources)
