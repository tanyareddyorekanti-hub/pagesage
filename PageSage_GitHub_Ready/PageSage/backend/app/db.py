from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterator

from .config import settings


def connect() -> sqlite3.Connection:
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(settings.database_path, timeout=20, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA busy_timeout = 20000")
    return connection


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    connection = connect()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_db() -> None:
    with db_session() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                filename TEXT NOT NULL,
                title TEXT NOT NULL,
                file_path TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                page_count INTEGER NOT NULL,
                text_chars INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'ready',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, sha256)
            );
            CREATE INDEX IF NOT EXISTS idx_documents_user_created ON documents(user_id, created_at DESC);
            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doc_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                page_number INTEGER NOT NULL,
                chunk_index INTEGER NOT NULL,
                text TEXT NOT NULL,
                char_count INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_chunks_doc_page ON chunks(doc_id, page_number);
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doc_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                sources_json TEXT NOT NULL DEFAULT '[]',
                answer_mode TEXT NOT NULL DEFAULT 'extractive',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_messages_doc ON messages(doc_id, id);
            """
        )
        # FTS5 keeps lexical retrieval local, fast, and independent of external services.
        db.execute(
            """CREATE VIRTUAL TABLE IF NOT EXISTS chunk_search USING fts5(
                doc_id UNINDEXED, user_id UNINDEXED, chunk_id UNINDEXED,
                page_number UNINDEXED, text, tokenize='unicode61 remove_diacritics 2'
            )"""
        )
        # Repair an interrupted/rebuilt index without touching source documents.
        indexed = db.execute("SELECT COUNT(*) AS n FROM chunk_search").fetchone()["n"]
        chunks = db.execute("SELECT COUNT(*) AS n FROM chunks").fetchone()["n"]
        if indexed != chunks:
            db.execute("DELETE FROM chunk_search")
            db.execute(
                "INSERT INTO chunk_search(doc_id,user_id,chunk_id,page_number,text) "
                "SELECT doc_id,user_id,id,page_number,text FROM chunks"
            )
