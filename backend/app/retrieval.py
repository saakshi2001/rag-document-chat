"""Hybrid retrieval: semantic (vector) search and keyword (BM25) search, merged by rank.

Vectors find paraphrases; keywords find exact tokens such as part numbers and error codes that
embeddings blur together. Both searches only ever see the current user's chunks.
"""
import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np
from sqlalchemy.orm import Session

from . import models, rag

USE_PG_VECTOR = os.environ.get("USE_PG_VECTOR", "1") in ("1", "true", "True") and "postgres" in os.environ.get("DATABASE_URL", "")

TOP_K = int(os.environ.get("RETRIEVAL_TOP_K", "8"))
CANDIDATES = 20   # how many results each search contributes
RRF_K = 60        # standard constant for reciprocal rank fusion

_STOPWORDS = frozenset(
    "a an and are as at be been by can did do does for from had has have how i in is it its many may much "
    "must my of on or our should that the their there these they this to was we were what when where which "
    "who will with you your".split())


@dataclass
class RetrievedChunk:
    chunk_id: int
    document_id: int
    filename: str
    content: str
    page: Optional[int] = None
    score: Optional[float] = None   # cosine similarity to the question, higher is better


def _tokens(text: str) -> List[str]:
    out = []
    for token in re.findall(r"[a-z0-9]+(?:[-.][a-z0-9]+)*", text.lower()):
        if token in _STOPWORDS:
            continue
        if token.isalpha() and len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
        out.append(token)
    return out


def _bm25(query: str, texts: Dict[int, str], k1: float = 1.5, b: float = 0.75) -> List[int]:
    """Chunk ids ordered by keyword relevance, best first; chunks sharing no word are left out."""
    counts = {chunk_id: Counter(_tokens(text)) for chunk_id, text in texts.items()}
    lengths = {chunk_id: sum(c.values()) for chunk_id, c in counts.items()}
    average = (sum(lengths.values()) / len(lengths)) or 1.0
    scores: Dict[int, float] = {}
    for term in set(_tokens(query)):
        matching = [chunk_id for chunk_id, c in counts.items() if term in c]
        idf = math.log(1 + (len(counts) - len(matching) + 0.5) / (len(matching) + 0.5))
        for chunk_id in matching:
            tf = counts[chunk_id][term]
            norm = tf + k1 * (1 - b + b * lengths[chunk_id] / average)
            scores[chunk_id] = scores.get(chunk_id, 0.0) + idf * tf * (k1 + 1) / norm
    return sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))


def _scoped(query, owner_id: int, document_ids: Optional[List[int]]):
    query = query.join(models.Document, models.Document.id == models.DocumentChunk.document_id).filter(
        models.Document.owner_id == owner_id)
    if document_ids:
        query = query.filter(models.Document.id.in_(document_ids))
    return query


def _similarities(db: Session, owner_id: int, query: str, document_ids: Optional[List[int]]) -> Dict[int, float]:
    """Cosine similarity per chunk id: the nearest chunks on Postgres, every chunk on SQLite."""
    chunk = models.DocumentChunk
    question = np.asarray(rag.embed_single(query), dtype=np.float32)
    if USE_PG_VECTOR:
        distance = chunk.embedding.cosine_distance(question)
        rows = (
            _scoped(db.query(chunk.id, distance), owner_id, document_ids)
            .filter(chunk.embedding.isnot(None))
            .order_by(distance)
            .limit(CANDIDATES)
            .all()
        )
        return {chunk_id: 1.0 - float(d) for chunk_id, d in rows if d is not None and not math.isnan(d)}

    rows = _scoped(db.query(chunk.id, chunk.embedding), owner_id, document_ids).filter(chunk.embedding.isnot(None)).all()
    if not rows:
        return {}
    matrix = np.vstack([np.asarray(embedding, dtype=np.float32) for _, embedding in rows])
    norms = np.linalg.norm(matrix, axis=1) * np.linalg.norm(question)
    values = (matrix @ question) / np.maximum(norms, 1e-9)
    return {chunk_id: float(value) for (chunk_id, _), value in zip(rows, values)}


def retrieve_chunks(
    db: Session,
    owner_id: int,
    query: str,
    document_ids: Optional[List[int]] = None,
    top_k: int = TOP_K,
) -> List[RetrievedChunk]:
    chunk = models.DocumentChunk
    rows = _scoped(db.query(chunk.id, chunk.document_id, models.Document.filename, chunk.content, chunk.page),
                   owner_id, document_ids).all()
    if not rows:
        return []
    by_id = {row[0]: row for row in rows}

    similarity = _similarities(db, owner_id, query, document_ids)
    by_meaning = sorted(similarity, key=lambda chunk_id: (-similarity[chunk_id], chunk_id))[:CANDIDATES]
    by_keyword = _bm25(query, {row[0]: rag.with_title(row[2], row[3]) for row in rows})[:CANDIDATES]

    fused: Dict[int, float] = {}
    for ranking in (by_meaning, by_keyword):
        for rank, chunk_id in enumerate(ranking, 1):
            fused[chunk_id] = fused.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)

    best = sorted(fused, key=lambda chunk_id: (-fused[chunk_id], chunk_id))[:top_k]
    return [
        RetrievedChunk(*by_id[chunk_id], score=similarity.get(chunk_id))
        for chunk_id in best if chunk_id in by_id
    ]
