"""Attach source numbers to an answer after it is written.

Small models lose accuracy when asked to track citation numbers while answering, so the model writes
plain sentences and each one is matched here to the passage that shares its figures and terms.
"""
import re
from typing import List

from .retrieval import RetrievedChunk, _tokens
from .rag import with_title

# Below this share of matching terms a sentence gets no citation rather than a doubtful one.
MIN_OVERLAP = 0.5
_NUMBER_WEIGHT = 3
_NUMBER_WORDS = {word: str(n) for n, word in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")


def _overlap(sentence: str, passage: set) -> float:
    weights = {token: _NUMBER_WEIGHT if any(ch.isdigit() for ch in token) else 1 for token in _terms(sentence)}
    if not weights:
        return 0.0
    return sum(weight for token, weight in weights.items() if token in passage) / sum(weights.values())


def _terms(text: str) -> set:
    """Words and figures, spelled one way: 1,350 = 1350, seven = 7, HR-220 = hr220."""
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    return {_NUMBER_WORDS.get(token, token.replace("-", "")) for token in _tokens(text)}


def repair_decimals(answer: str, chunks: List[RetrievedChunk]) -> str:
    """Undo a quirk of small models that write "97. 5", but only when a passage really says 97.5."""
    text = " ".join(chunk.content for chunk in chunks)

    def fix(match):
        joined = f"{match[1]}.{match[2]}"
        return joined if re.search(rf"(?<![\d.]){re.escape(joined)}(?!\d)", text) else match[0]

    return re.sub(r"(\d+)\. (\d+)", fix, answer)


def add_citations(answer: str, chunks: List[RetrievedChunk]) -> str:
    """Return the answer with [n] after each supported sentence; n is the passage's position in chunks."""
    passages = [_terms(with_title(chunk.filename, chunk.content)) for chunk in chunks]
    lines = []
    for line in re.sub(r"\s*\[\d+(?:\s*,\s*\d+)*\]", "", answer).splitlines():
        cited = []
        for sentence in _SENTENCE.split(line):
            scores = [_overlap(sentence, passage) for passage in passages]
            best = max(range(len(scores)), key=scores.__getitem__, default=None)
            if best is not None and scores[best] >= MIN_OVERLAP:
                end = re.search(r"[.!?:]*\s*$", sentence).start()
                sentence = f"{sentence[:end]} [{best + 1}]{sentence[end:]}"
            cited.append(sentence)
        lines.append(" ".join(cited))
    return "\n".join(lines)
