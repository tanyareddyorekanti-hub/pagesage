from __future__ import annotations

import re


def split_page(text: str, size: int = 1200, overlap: int = 180) -> list[str]:
    """Split one PDF page into overlapping chunks; page boundaries are never crossed."""
    text = re.sub(r"[ \t]+", " ", text).strip()
    text = re.sub(r"\n{3,}", "\n\n", text)
    if not text:
        return []
    if size < 200 or overlap < 0 or overlap >= size:
        raise ValueError("Chunk size/overlap configuration is invalid.")
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            # Prefer paragraph/sentence boundaries when reasonably close to the limit.
            boundary = max(text.rfind("\n", start + size // 2, end), text.rfind(". ", start + size // 2, end))
            if boundary > start:
                end = boundary + (1 if text[boundary] == "\n" else 2)
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks
