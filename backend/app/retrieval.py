import os
from dataclasses import dataclass
from typing import List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from . import models, rag

USE_PG_VECTOR = os.environ.get("USE_PG_VECTOR", "1") in ("1", "true", "True") and "postgres" in os.environ.get("DATABASE_URL", "")


@dataclass
class RetrievedChunk:
    chunk_id: int
    document_id: int
    filename: str
    content: str
    score: Optional[float] = None


def retrieve_chunks(
    db: Session,
    owner_id: int,
    query: str,
    document_ids: Optional[List[int]] = None,
    top_k: int = 5,
) -> List[RetrievedChunk]:
    if USE_PG_VECTOR:
        return _retrieve_pgvector(db, owner_id, query, document_ids, top_k)
    return _retrieve_faiss(db, owner_id, query, document_ids, top_k)


def _document_id_filter(document_ids: Optional[List[int]]) -> tuple[str, dict]:
    if not document_ids:
        return "", {}
    placeholders = ", ".join(f":doc_id_{index}" for index in range(len(document_ids)))
    clause = f"AND documents.id IN ({placeholders}) "
    params = {f"doc_id_{index}": doc_id for index, doc_id in enumerate(document_ids)}
    return clause, params


def _retrieve_pgvector(
    db: Session,
    owner_id: int,
    query: str,
    document_ids: Optional[List[int]],
    top_k: int,
) -> List[RetrievedChunk]:
    q_emb = rag.embed_single(query).tolist()
    doc_filter, doc_params = _document_id_filter(document_ids)
    sql = text(
        "SELECT document_chunks.id, document_chunks.document_id, documents.filename, "
        "document_chunks.content, document_chunks.embedding <-> :q AS distance "
        "FROM document_chunks "
        "JOIN documents ON documents.id = document_chunks.document_id "
        "WHERE documents.owner_id = :owner_id "
        f"{doc_filter}"
        "ORDER BY document_chunks.embedding <-> :q "
        "LIMIT :top_k"
    )
    params = {"q": q_emb, "owner_id": owner_id, "top_k": top_k, **doc_params}

    try:
        rows = db.execute(sql, params).fetchall()
        return [
            RetrievedChunk(
                chunk_id=row[0],
                document_id=row[1],
                filename=row[2],
                content=row[3],
                score=float(row[4]) if row[4] is not None else None,
            )
            for row in rows
        ]
    except Exception:
        db.rollback()
        q = (
            db.query(models.DocumentChunk, models.Document)
            .join(models.Document, models.Document.id == models.DocumentChunk.document_id)
            .filter(models.Document.owner_id == owner_id)
        )
        if document_ids:
            q = q.filter(models.Document.id.in_(document_ids))
        rows = q.limit(top_k).all()
        return [
            RetrievedChunk(
                chunk_id=chunk.id,
                document_id=doc.id,
                filename=doc.filename,
                content=chunk.content,
            )
            for chunk, doc in rows
        ]


def _retrieve_faiss(
    db: Session,
    owner_id: int,
    query: str,
    document_ids: Optional[List[int]],
    top_k: int,
) -> List[RetrievedChunk]:
    if rag._index is None:
        return []

    allowed_ids = set(document_ids) if document_ids else None
    results = rag.query_index(query, top_k=top_k * 4)
    chunks: List[RetrievedChunk] = []
    for chunk_id, score in results:
        row = (
            db.query(models.DocumentChunk, models.Document)
            .join(models.Document, models.Document.id == models.DocumentChunk.document_id)
            .filter(
                models.DocumentChunk.id == chunk_id,
                models.Document.owner_id == owner_id,
            )
            .first()
        )
        if not row:
            continue
        chunk, doc = row
        if allowed_ids is not None and chunk.document_id not in allowed_ids:
            continue
        chunks.append(
            RetrievedChunk(
                chunk_id=chunk.id,
                document_id=doc.id,
                filename=doc.filename,
                content=chunk.content,
                score=score,
            )
        )
        if len(chunks) >= top_k:
            break
    return chunks
