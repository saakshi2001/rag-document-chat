"""Answer generation through any OpenAI-compatible API.

The default is a free model running locally in Ollama. Set LLM_BASE_URL, LLM_MODEL and LLM_API_KEY
to use another provider, or just OPENAI_API_KEY for OpenAI. An empty LLM_BASE_URL turns the LLM off.
"""
import logging
import os
import re
from dataclasses import dataclass
from typing import List, Optional

logger = logging.getLogger("rag_backend")

DEFAULT_BASE_URL = "http://localhost:11434/v1"
DEFAULT_MODEL = "qwen2.5:3b"
NOT_FOUND = "I cannot find this in the uploaded documents."

SYSTEM_PROMPT = "You answer questions about the user's documents. Be accurate and brief."

# The instructions sit after the passages, next to the question: small models follow them better there.
USER_PROMPT = """{context}

---
Answer the question using ONLY the document extracts above. Similar documents can hold different values, so use the extract about the exact product, organisation or year asked about. Give every fact the question asks for, with units, in one or two sentences. If the extracts do not contain the answer, say "{not_found}"

Question: {query}"""


@dataclass
class LLMConfig:
    base_url: str
    model: str
    api_key: str


def get_config() -> Optional[LLMConfig]:
    base_url = os.environ.get("LLM_BASE_URL")
    openai_key = os.environ.get("OPENAI_API_KEY")
    if base_url is None and openai_key:
        return LLMConfig("https://api.openai.com/v1", os.environ.get("OPENAI_MODEL") or "gpt-3.5-turbo", openai_key)
    if base_url is None:
        base_url = DEFAULT_BASE_URL
    if not base_url.strip():
        return None
    return LLMConfig(base_url, os.environ.get("LLM_MODEL") or DEFAULT_MODEL, os.environ.get("LLM_API_KEY") or "not-needed")


def _client(config: LLMConfig, timeout: float, retries: int):
    from openai import OpenAI

    return OpenAI(api_key=config.api_key, base_url=config.base_url, timeout=timeout, max_retries=retries)


def is_reachable() -> bool:
    """True if the provider answers and offers the configured model."""
    config = get_config()
    if config is None:
        return False
    try:
        return config.model in {model.id for model in _client(config, 2, 0).models.list()}
    except Exception:
        return False


def build_context(chunks) -> str:
    """Label each passage with its document, so the model can tell similar documents apart."""
    parts = []
    for chunk in chunks:
        page = f", page {chunk.page}" if chunk.page else ""
        parts.append(f"--- {chunk.filename}{page} ---\n{chunk.content}")
    return "\n\n".join(parts)


def generate_answer(query: str, context: str) -> Optional[str]:
    config = get_config()
    if config is None:
        return None
    try:
        response = _client(config, 120, 1).chat.completions.create(
            model=config.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": USER_PROMPT.format(context=context, query=query, not_found=NOT_FOUND)},
            ],
            max_tokens=400,
            temperature=0,
            seed=0,
        )
        return (response.choices[0].message.content or "").strip() or None
    except Exception as exc:
        logger.error("LLM call to %s failed: %s", config.base_url, exc)
        return None


def is_not_found(answer: str) -> bool:
    return bool(re.match(
        r"\W*((i|we) (cannot|can't|could not|couldn't) find|the (\w+ )?(extracts?|documents?) (do|does) not )", answer.lower()))


def fallback_answer(query: str, excerpts: List[str]) -> str:
    if not excerpts:
        return "No relevant content found in your uploaded documents. Try uploading a file first or rephrasing your question."
    preview = excerpts[0][:400]
    if len(excerpts[0]) > 400:
        preview += "..."
    config = get_config()
    if config is None:
        reason = "LLM is not configured (set LLM_BASE_URL or OPENAI_API_KEY for AI-generated answers). "
    else:
        reason = f"The LLM could not answer. Check that {config.model} is available at {config.base_url}. "
    return f"{reason}Most relevant excerpt:\n\n{preview}"
