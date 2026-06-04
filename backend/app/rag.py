import os
from typing import List, Tuple
import tempfile
import numpy as np
import faiss
from PyPDF2 import PdfReader

MODEL_NAME = os.environ.get("EMBED_MODEL", "all-MiniLM-L6-v2")
_embedder = None
_index = None
_id_map = []


def _get_embedder():
    """Lazily load the sentence-transformers model on first use.

    Importing/instantiating the model is expensive (pulls in torch and
    downloads weights), so we defer it until an embedding is actually
    requested. This keeps process startup fast and lets callers that mock
    out embedding (e.g. tests) avoid the heavy dependency entirely.
    """
    global _embedder
    if _embedder is None:
        from sentence_transformers import SentenceTransformer

        _embedder = SentenceTransformer(MODEL_NAME)
    return _embedder


def extract_text_from_pdf(file_path: str) -> str:
    reader = PdfReader(file_path)
    texts = []
    for p in reader.pages:
        texts.append(p.extract_text() or "")
    return "\n".join(texts)


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> List[str]:
    tokens = text.split()
    chunks = []
    i = 0
    while i < len(tokens):
        chunk = tokens[i:i+chunk_size]
        chunks.append(" ".join(chunk))
        i += chunk_size - overlap
    return chunks


def init_index(dim: int):
    global _index, _id_map
    if _index is None:
        _index = faiss.IndexFlatL2(dim)
        _id_map = []


def embed_texts(texts: List[str]) -> List[np.ndarray]:
    return _get_embedder().encode(texts, convert_to_numpy=True)


def add_chunks_to_index(chunk_texts: List[str], chunk_ids: List[int]):
    global _index, _id_map
    embs = embed_texts(chunk_texts)
    if _index is None:
        init_index(embs.shape[1])
    _index.add(embs)
    _id_map.extend(chunk_ids)


def embed_single(text: str):
    arr = _get_embedder().encode([text], convert_to_numpy=True)
    return arr[0]


def query_index(query: str, top_k: int = 5) -> List[Tuple[int, float]]:
    q_emb = embed_texts([query])[0]
    D, I = _index.search(np.array([q_emb]), top_k)
    results = []
    for score, idx in zip(D[0], I[0]):
        if idx < 0 or idx >= len(_id_map):
            continue
        results.append((int(_id_map[idx]), float(score)))
    return results
