import os
import logging
from typing import List

logger = logging.getLogger("rag_backend")


def generate_answer(query: str, context: str) -> str:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return None

    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        prompt = (
            "You are a helpful assistant. Answer the question using ONLY the provided context. "
            "If the answer is not in the context, say you cannot find it in the uploaded documents. "
            "Be concise and reference document details when relevant.\n\n"
            f"Context:\n{context}\n\nQuestion: {query}\n\nAnswer:"
        )
        response = client.chat.completions.create(
            model=os.environ.get("OPENAI_MODEL", "gpt-3.5-turbo"),
            messages=[{"role": "user", "content": prompt}],
            max_tokens=500,
            temperature=0.2,
        )
        return response.choices[0].message.content.strip()
    except Exception as exc:
        logger.error("OpenAI generation failed: %s", exc)
        return None


def fallback_answer(query: str, excerpts: List[str]) -> str:
    if not excerpts:
        return "No relevant content found in your uploaded documents. Try uploading a file first or rephrasing your question."
    preview = excerpts[0][:400]
    if len(excerpts[0]) > 400:
        preview += "..."
    return (
        "LLM is not configured (set OPENAI_API_KEY for AI-generated answers). "
        f"Most relevant excerpt:\n\n{preview}"
    )
