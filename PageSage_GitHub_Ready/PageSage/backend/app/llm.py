from __future__ import annotations

from typing import Any

import httpx
import re

from .config import settings
from .retrieval import extractive_answer


async def generate_answer(question: str, passages: list[dict[str, Any]]) -> tuple[str, str, str]:
    """Use a configured LLM, falling back transparently to verbatim retrieval."""
    fallback, _ = extractive_answer(question, passages)
    if not passages:
        return fallback, "extractive", "No matching source passages were retrieved; no model was asked to guess."
    if settings.llm_provider == "extractive":
        return fallback, "extractive", "Grounded extractive mode: answers quote matching sentences from your PDF."

    context = "\n\n".join(
        f"[SOURCE {i} | PAGE {p['page']}]\n{p['text'][:2400]}"
        for i, p in enumerate(passages[:8], start=1)
    )
    system = (
        "You are PageSage, a careful document research assistant. Answer only from the supplied PDF excerpts. "
        "Never use outside knowledge to fill gaps. If the excerpts do not answer the question, say so clearly. "
        "Cite every substantive claim with the exact page notation [p. N] from the supplied sources. "
        "Do not invent page numbers, facts, quotations, or references. Keep the answer clear and concise."
    )
    user = f"QUESTION:\n{question}\n\nPDF EXCERPTS:\n{context}\n\nAnswer with page citations."
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=8.0)) as client:
            if settings.llm_provider == "openai":
                base = settings.openai_base_url.rstrip("/")
                response = await client.post(
                    f"{base}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"},
                    json={
                        "model": settings.openai_model,
                        "temperature": 0.1,
                        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                    },
                )
                response.raise_for_status()
                answer = response.json()["choices"][0]["message"]["content"].strip()
                if not answer:
                    raise ValueError("The model returned an empty answer.")
                answer = _enforce_page_citations(answer, passages)
                return answer, "openai", f"AI-assisted answer using {settings.openai_model}; grounded in retrieved PDF pages."

            response = await client.post(
                f"{settings.ollama_base_url.rstrip('/')}/api/chat",
                json={
                    "model": settings.ollama_model,
                    "stream": False,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                    "options": {"temperature": 0.1},
                },
            )
            response.raise_for_status()
            answer = response.json().get("message", {}).get("content", "").strip()
            if not answer:
                raise ValueError("The local model returned an empty answer.")
            answer = _enforce_page_citations(answer, passages)
            return answer, "ollama", f"AI-assisted answer using local Ollama model {settings.ollama_model}."
    except Exception as exc:
        # Avoid exposing provider credentials, URLs, or raw upstream errors to the user.
        return fallback, "extractive_fallback", f"The configured AI provider was unavailable; showing grounded excerpts instead ({type(exc).__name__})."


def _enforce_page_citations(answer: str, passages: list[dict[str, Any]]) -> str:
    """Strip fabricated page labels and ensure at least one retrieved page is cited."""
    allowed = {int(item["page"]) for item in passages}
    cited: set[int] = set()

    def keep_or_remove(match: re.Match[str]) -> str:
        page = int(match.group(1))
        if page in allowed:
            cited.add(page)
            return f"[p. {page}]"
        return ""

    answer = re.sub(r"\[(?:p(?:age)?\.?\s*)(\d+)\]", keep_or_remove, answer, flags=re.I)
    if not cited:
        page_refs = ", ".join(f"[p. {page}]" for page in sorted(allowed)[:5])
        answer = answer.rstrip() + "\n\nSources: " + page_refs
    return answer.strip()
