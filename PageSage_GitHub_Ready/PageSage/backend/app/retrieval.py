from __future__ import annotations

import re
import sqlite3
from collections import Counter
from typing import Any

_WORD = re.compile(r"[\w'-]{2,}", re.UNICODE)
_SUMMARY_INTENT = re.compile(r"\b(summary|summari[sz]e|overview|main (points|findings|ideas|takeaways|topics)|key (points|findings|ideas|terms)|important terms|explain.{0,20}terms|conclusion|what.{0,24}(about|contains)|describe the document)\b", re.I)
_STOP_WORDS = {"what", "which", "who", "whom", "when", "where", "why", "how", "does", "do", "did", "is", "are", "was", "were", "be", "been", "being", "the", "a", "an", "and", "or", "but", "if", "then", "than", "of", "to", "in", "on", "at", "by", "for", "from", "with", "without", "into", "about", "as", "it", "its", "this", "that", "these", "those", "my", "your", "our", "their", "can", "could", "would", "should", "will", "shall", "may", "might", "must", "please", "tell", "me", "give", "show", "explain", "document", "pdf", "file", "main"}


def query_terms(question: str) -> list[str]:
    terms = [t.lower() for t in _WORD.findall(question) if len(t) <= 40 and t.lower() not in _STOP_WORDS]
    # Keep query bounded, preserving first occurrence order.
    return list(dict.fromkeys(terms))[:18]


def retrieve(db: sqlite3.Connection, user_id: int, doc_id: str, question: str, limit: int = 8) -> list[dict[str, Any]]:
    terms = query_terms(question)
    if _SUMMARY_INTENT.search(question):
        all_rows = db.execute(
            "SELECT id,page_number,text FROM chunks WHERE doc_id=? AND user_id=? ORDER BY page_number,chunk_index",
            (doc_id, user_id),
        ).fetchall()
        if not all_rows:
            return []
        # Prefer one representative chunk per page before sampling, so long pages
        # do not crowd every other page out of a document overview.
        rows_by_page: dict[int, Any] = {}
        for row in all_rows:
            rows_by_page.setdefault(int(row["page_number"]), row)
        rows = list(rows_by_page.values())
        if len(rows) > min(limit, 6):
            count = min(limit, 6)
            indices = sorted({round(i * (len(rows) - 1) / max(count - 1, 1)) for i in range(count)})
            rows = [rows[index] for index in indices]
        return [
            {"chunk_id": int(row["id"]), "page": int(row["page_number"]), "text": row["text"], "score": 1.0}
            for row in rows
        ]
    if not terms:
        return []

    # Each term is quoted and stripped to word characters before entering FTS5 MATCH.
    match_query = " OR ".join(f'"{term.replace(chr(34), "")}"' for term in terms)
    try:
        rows = db.execute(
            """SELECT c.id, c.page_number, c.text, bm25(chunk_search, 0,0,0,0,1.0) AS rank
               FROM chunk_search JOIN chunks c ON CAST(chunk_search.chunk_id AS INTEGER)=c.id
               WHERE chunk_search MATCH ? AND chunk_search.doc_id=? AND chunk_search.user_id=?
               ORDER BY rank LIMIT ?""",
            (match_query, doc_id, user_id, limit),
        ).fetchall()
        if rows:
            return [
                {"chunk_id": int(row["id"]), "page": int(row["page_number"]), "text": row["text"], "score": float(-row["rank"])}
                for row in rows
            ]
    except sqlite3.OperationalError:
        # Defensive fallback for SQLite builds without working FTS5 query support.
        pass

    rows = db.execute("SELECT id,page_number,text FROM chunks WHERE doc_id=? AND user_id=?", (doc_id, user_id)).fetchall()
    scored: list[dict[str, Any]] = []
    qset = set(terms)
    for row in rows:
        words = [w.lower() for w in _WORD.findall(row["text"])]
        counts = Counter(words)
        overlap = sum(min(counts[t], 3) for t in qset)
        if overlap:
            scored.append({"chunk_id": int(row["id"]), "page": int(row["page_number"]), "text": row["text"], "score": overlap / max(len(words), 1)})
    return sorted(scored, key=lambda x: x["score"], reverse=True)[:limit]


def extractive_answer(question: str, passages: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """Return verbatim high-signal sentences; this mode never invents a paraphrase."""
    if _SUMMARY_INTENT.search(question) and passages:
        overview: list[dict[str, Any]] = []
        seen_summary: set[str] = set()
        for passage in passages:
            sentences = re.split(r"(?<=[.!?])\s+|\n+", passage["text"])
            added = 0
            for sentence in sentences:
                sentence = re.sub(r"\s+", " ", sentence).strip(" \t\r\n•-")
                key = sentence.casefold()
                if len(sentence) < 35 or len(sentence) > 600 or key in seen_summary:
                    continue
                overview.append({"sentence": sentence, "page": passage["page"], "score": 1.0, "chunk_id": passage["chunk_id"]})
                seen_summary.add(key)
                added += 1
                if added >= 2 or len(overview) >= 6:
                    break
            if len(overview) >= 6:
                break
        if overview:
            answer = "Here is a concise overview, using passages from across the document:\n\n" + "\n\n".join(
                f'“{item["sentence"]}” [p. {item["page"]}]' for item in overview
            )
            return answer, overview
    terms = set(query_terms(question))
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()
    for passage in passages:
        sentences = re.split(r"(?<=[.!?])\s+|\n+", passage["text"])
        for sentence in sentences:
            sentence = re.sub(r"\s+", " ", sentence).strip(" \t\r\n•-")
            if len(sentence) < 35 or len(sentence) > 600:
                continue
            key = sentence.casefold()
            if key in seen:
                continue
            words = [w.lower() for w in _WORD.findall(sentence)]
            matches = len(terms.intersection(words))
            if matches == 0:
                continue
            density = matches / max(len(set(words)), 1)
            score = matches * 1.2 + density * 2 + float(passage.get("score", 0)) * 0.15
            candidates.append({"sentence": sentence, "page": passage["page"], "score": score, "chunk_id": passage["chunk_id"]})
            seen.add(key)
    candidates.sort(key=lambda x: x["score"], reverse=True)
    selected = candidates[:4]
    if not selected:
        return (
            "I couldn't find a sufficiently relevant passage in this document to answer that confidently. "
            "Try a more specific phrase or a term used in the document.",
            [],
        )
    answer = "\n\n".join(f'“{item["sentence"]}” [p. {item["page"]}]' for item in selected)
    return answer, selected
