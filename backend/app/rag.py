"""Text extraction, chunking and embedding."""
import os
import re
from dataclasses import dataclass
from typing import List, Optional

import numpy as np
from PyPDF2 import PdfReader
from sentence_transformers import SentenceTransformer

MODEL_NAME = os.environ.get("EMBED_MODEL", "all-MiniLM-L6-v2")
_embedder = SentenceTransformer(MODEL_NAME)

PAGE_BREAK = "\f"
# The embedding model ignores everything past 256 tokens, so a chunk (plus its title) must fit in that.
CHUNK_WORDS = 130
OVERLAP_WORDS = 30


@dataclass
class Chunk:
    content: str
    page: Optional[int] = None   # 1-based; None when the source has no pages


def extract_text_from_pdf(file_path: str) -> str:
    """Return the text of every page, separated by form feeds so chunks can keep page numbers."""
    reader = PdfReader(file_path)
    return PAGE_BREAK.join(page.extract_text() or "" for page in reader.pages)


def _sentences(text: str) -> List[str]:
    pieces: List[str] = []
    for block in re.split(r"\n\s*\n", text):
        for sentence in re.split(r"(?<=[.!?])\s+(?=[\"'(\[]?[A-Z0-9])", " ".join(block.split())):
            words = sentence.split()
            # Tables and code can run on without punctuation; cut those to size.
            for i in range(0, len(words), CHUNK_WORDS):
                pieces.append(" ".join(words[i:i + CHUNK_WORDS]))
    return pieces


def chunk_document(text: str, chunk_words: int = CHUNK_WORDS, overlap_words: int = OVERLAP_WORDS) -> List[Chunk]:
    """Pack whole sentences into chunks, repeating the last few so facts are not cut at a boundary."""
    pages = text.split(PAGE_BREAK)
    units = [
        (sentence, number if len(pages) > 1 else None)
        for number, page in enumerate(pages, 1)
        for sentence in _sentences(page)
    ]
    chunks: List[Chunk] = []
    current: list = []

    def size(items):
        return sum(len(sentence.split()) for sentence, _ in items)

    def flush(items):
        chunks.append(Chunk(" ".join(sentence for sentence, _ in items), items[0][1]))

    for unit in units:
        if current and size(current) + size([unit]) > chunk_words:
            flush(current)
            tail: list = []
            for previous in reversed(current):
                if size(tail) + size([previous]) > overlap_words:
                    break
                tail.insert(0, previous)
            current = tail if size(tail) + size([unit]) <= chunk_words else []
        current.append(unit)
    if current:
        flush(current)
    return chunks


def title_from_filename(filename: str) -> str:
    return re.sub(r"[_\-.\s]+", " ", os.path.splitext(filename)[0]).strip()


def with_title(filename: str, content: str) -> str:
    """Text to index: a passage alone often does not say which document or product it is about."""
    return f"{title_from_filename(filename)}: {content}"


def embed_texts(texts: List[str]) -> np.ndarray:
    return _embedder.encode(texts, convert_to_numpy=True)


def embed_single(text: str) -> np.ndarray:
    return embed_texts([text])[0]
