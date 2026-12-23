import os
import hashlib
import logging
import uuid
from datetime import datetime

from fastapi import FastAPI, Depends, UploadFile, File, HTTPException, Form, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text, func
from sqlalchemy.orm import Session

from . import db, models, auth, rag, schemas, cache, citations, llm, retrieval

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
    db.add_missing_columns()


def _chunk_to_source(chunk: retrieval.RetrievedChunk) -> schemas.SourceCitation:
    excerpt = chunk.content[:320]
    if len(chunk.content) > 320:
        excerpt += "..."
    return schemas.SourceCitation(
        chunk_id=chunk.chunk_id,
        document_id=chunk.document_id,
        filename=chunk.filename,
        excerpt=excerpt,
        content=chunk.content,
        page=chunk.page,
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
    config = llm.get_config()
    return schemas.HealthResponse(
        status=status,
        database=db_ok,
        redis=redis_ok,
        llm=llm.is_reachable(),
        model=config.model if config else None,
    )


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

        chunks = rag.chunk_document(extracted)
        embeddings = rag.embed_texts([rag.with_title(file.filename, chunk.content) for chunk in chunks])

        # One transaction, so a failure never leaves a half-indexed document behind.
        doc = models.Document(owner_id=current_user.id, filename=file.filename)
        db_session.add(doc)
        db_session.flush()
        db_session.add_all(
            models.DocumentChunk(document_id=doc.id, content=chunk.content, page=chunk.page, embedding=embedding.tolist())
            for chunk, embedding in zip(chunks, embeddings)
        )
        db_session.commit()
        db_session.refresh(doc)
        cache.clear_user(current_user.id)

        logger.info(
            "request_id=%s upload doc_id=%s chunks=%s user_id=%s",
            request_id,
            doc.id,
            len(chunks),
            current_user.id,
        )
        return {"document_id": doc.id, "chunk_count": len(chunks)}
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
    cache.clear_user(current_user.id)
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
        return schemas.QueryResponse(**cached)

    retrieved = retrieval.retrieve_chunks(
        db_session,
        owner_id=current_user.id,
        query=req.query,
        document_ids=document_ids,
    )
    if not retrieved and not db_session.query(models.Document.id).filter(
        models.Document.owner_id == current_user.id
    ).first():
        raise HTTPException(status_code=400, detail="No documents indexed yet")

    generated = llm.generate_answer(req.query, llm.build_context(retrieved)) if retrieved else None
    answered = generated is not None and not llm.is_not_found(generated)
    if answered:
        generated = citations.add_citations(citations.repair_decimals(generated, retrieved), retrieved)
    response = schemas.QueryResponse(
        answer=generated or llm.fallback_answer(req.query, [chunk.content for chunk in retrieved]),
        sources=[_chunk_to_source(chunk) for chunk in retrieved],
        answered=answered,
    )
    if generated is not None:   # a failed LLM call should be retried, not remembered
        cache.set_cached(cache_key, response.dict(), ttl=300)
    logger.info("request_id=%s query completed sources=%s", request_id, len(retrieved))
    return response
