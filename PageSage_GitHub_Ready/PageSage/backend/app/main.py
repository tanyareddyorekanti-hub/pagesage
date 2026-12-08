from __future__ import annotations

import hashlib
import io
import json
import logging
import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from pypdf import PdfReader

from .chunking import split_page
from .config import settings, validate_settings
from .db import db_session, init_db
from .llm import generate_answer
from .retrieval import retrieve
from .security import create_access_token, decode_access_token, hash_password, verify_password

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("pagesage")

@asynccontextmanager
async def lifespan(_: FastAPI):
    validate_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    (settings.data_dir / "uploads").mkdir(parents=True, exist_ok=True)
    init_db()
    logger.info("PageSage ready (LLM provider: %s)", settings.llm_provider)
    yield


app = FastAPI(
    title="PageSage API",
    description="Secure, page-cited document question answering.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
)

origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

bearer = HTTPBearer(auto_error=False)


class AuthPayload(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    name: str | None = Field(default=None, max_length=80)


class AskPayload(BaseModel):
    question: str = Field(min_length=3, max_length=2000)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def public_user(row: Any) -> dict[str, Any]:
    return {"id": int(row["id"]), "email": row["email"], "name": row["name"]}


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict[str, Any]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Sign in to continue.", headers={"WWW-Authenticate": "Bearer"})
    user_id = decode_access_token(credentials.credentials)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Your session has expired. Please sign in again.", headers={"WWW-Authenticate": "Bearer"})
    with db_session() as db:
        row = db.execute("SELECT id,email,name FROM users WHERE id=?", (user_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Account not found. Please sign in again.")
    return public_user(row)


def owned_document(db: Any, doc_id: str, user_id: int) -> Any:
    row = db.execute("SELECT * FROM documents WHERE id=? AND user_id=?", (doc_id, user_id)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return row


def document_json(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "filename": row["filename"],
        "title": row["title"],
        "page_count": int(row["page_count"]),
        "text_chars": int(row["text_chars"]),
        "status": row["status"],
        "created_at": row["created_at"],
    }


def clean_filename(value: str | None) -> str:
    name = Path((value or "document.pdf").replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    if not name:
        name = "document.pdf"
    if not name.lower().endswith(".pdf"):
        name += ".pdf"
    return name[:180]


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "service": "pagesage-api", "version": "1.0.0", "answer_mode": settings.llm_provider}


@app.post("/api/auth/register")
def register(payload: AuthPayload) -> dict[str, Any]:
    if not settings.allow_registration:
        raise HTTPException(status_code=403, detail="New account registration is disabled.")
    email = payload.email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    name = (payload.name or email.split("@")[0]).strip()
    if not name:
        raise HTTPException(status_code=422, detail="Name cannot be empty.")
    with db_session() as db:
        try:
            cursor = db.execute(
                "INSERT INTO users(email,name,password_hash) VALUES(?,?,?)",
                (email, name[:80], hash_password(payload.password)),
            )
        except Exception as exc:
            if "UNIQUE" in str(exc).upper():
                raise HTTPException(status_code=409, detail="An account with this email already exists.") from exc
            raise
        user_id = int(cursor.lastrowid)
        user = db.execute("SELECT id,email,name FROM users WHERE id=?", (user_id,)).fetchone()
    return {"access_token": create_access_token(user_id), "token_type": "bearer", "user": public_user(user)}


@app.post("/api/auth/login")
def login(payload: AuthPayload) -> dict[str, Any]:
    email = payload.email.strip().lower()
    with db_session() as db:
        row = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if row is None or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    return {"access_token": create_access_token(int(row["id"])), "token_type": "bearer", "user": public_user(row)}


@app.get("/api/auth/me")
def me(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    return {"user": user}


@app.get("/api/stats")
def stats(user: dict[str, Any] = Depends(current_user)) -> dict[str, int]:
    with db_session() as db:
        row = db.execute(
            """SELECT COUNT(DISTINCT d.id) AS documents,
                      COALESCE(SUM(CASE WHEN d.status='ready' THEN d.page_count ELSE 0 END),0) AS pages,
                      (SELECT COUNT(*) FROM messages m WHERE m.user_id=? AND m.role='user') AS questions
               FROM documents d WHERE d.user_id=?""",
            (user["id"], user["id"]),
        ).fetchone()
    return {"documents": int(row["documents"]), "pages": int(row["pages"]), "questions": int(row["questions"])}


@app.get("/api/documents")
def list_documents(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    with db_session() as db:
        rows = db.execute(
            """SELECT d.*,
                      (SELECT COUNT(*) FROM messages m WHERE m.doc_id=d.id AND m.role='user') AS question_count
               FROM documents d WHERE d.user_id=? ORDER BY d.created_at DESC""",
            (user["id"],),
        ).fetchall()
    documents = [document_json(row) | {"question_count": int(row["question_count"])} for row in rows]
    return {"documents": documents}


@app.post("/api/documents", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    title: str | None = Form(default=None, max_length=120),
    user: dict[str, Any] = Depends(current_user),
) -> dict[str, Any]:
    filename = clean_filename(file.filename)
    if file.content_type not in {"application/pdf", "application/octet-stream", "binary/octet-stream", None} and not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="Only PDF files are supported.")
    data = await file.read(settings.max_upload_bytes + 1)
    await file.close()
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail=f"PDF is too large. Maximum size is {settings.max_upload_mb} MB.")
    if not data or b"%PDF-" not in data[:1024]:
        raise HTTPException(status_code=415, detail="This file does not look like a valid PDF.")
    digest = hashlib.sha256(data).hexdigest()

    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            try:
                if reader.decrypt("") == 0:
                    raise HTTPException(status_code=422, detail="This PDF is password-protected. Upload an unlocked copy.")
            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(status_code=422, detail="This PDF is password-protected or could not be unlocked.") from exc
        page_count = len(reader.pages)
        if page_count < 1:
            raise HTTPException(status_code=422, detail="The PDF contains no pages.")
        if page_count > settings.max_pdf_pages:
            raise HTTPException(status_code=413, detail=f"This PDF has {page_count} pages. The limit is {settings.max_pdf_pages} pages.")
        page_text: list[tuple[int, str]] = []
        total_chars = 0
        for page_number, page in enumerate(reader.pages, start=1):
            try:
                extracted = page.extract_text(extraction_mode="layout") or ""
            except TypeError:
                extracted = page.extract_text() or ""
            except Exception:
                logger.warning("Text extraction failed on page %s of %s", page_number, filename)
                extracted = ""
            extracted = extracted.replace("\x00", "").strip()
            total_chars += len(extracted)
            if total_chars > settings.max_extracted_chars:
                raise HTTPException(status_code=413, detail="Extracted PDF text exceeds the configured processing limit.")
            page_text.append((page_number, extracted))
    except HTTPException:
        raise
    except Exception as exc:
        logger.info("Rejected unreadable PDF %s: %s", filename, type(exc).__name__)
        raise HTTPException(status_code=422, detail="The PDF could not be read. It may be damaged or unsupported.") from exc

    doc_id = str(uuid.uuid4())
    safe_path = settings.data_dir / "uploads" / f"{doc_id}.pdf"
    safe_path.write_bytes(data)
    doc_title = (title or Path(filename).stem).strip()[:120] or Path(filename).stem[:120]
    status = "ready" if total_chars else "needs_ocr"
    inserted_chunks = 0
    try:
        with db_session() as db:
            duplicate = db.execute("SELECT id FROM documents WHERE user_id=? AND sha256=?", (user["id"], digest)).fetchone()
            if duplicate:
                raise HTTPException(status_code=409, detail="This PDF is already in your library.")
            db.execute(
                """INSERT INTO documents(id,user_id,filename,title,file_path,sha256,page_count,text_chars,status)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (doc_id, user["id"], filename, doc_title, str(safe_path), digest, page_count, total_chars, status),
            )
            for page_number, text in page_text:
                chunks = split_page(text, settings.chunk_size, settings.chunk_overlap)
                for chunk_index, chunk in enumerate(chunks):
                    cursor = db.execute(
                        "INSERT INTO chunks(doc_id,user_id,page_number,chunk_index,text,char_count) VALUES(?,?,?,?,?,?)",
                        (doc_id, user["id"], page_number, chunk_index, chunk, len(chunk)),
                    )
                    db.execute(
                        "INSERT INTO chunk_search(doc_id,user_id,chunk_id,page_number,text) VALUES(?,?,?,?,?)",
                        (doc_id, user["id"], int(cursor.lastrowid), page_number, chunk),
                    )
                    inserted_chunks += 1
    except Exception:
        safe_path.unlink(missing_ok=True)
        raise

    return {
        "document": {
            "id": doc_id,
            "filename": filename,
            "title": doc_title,
            "page_count": page_count,
            "text_chars": total_chars,
            "status": status,
            "created_at": utc_now(),
            "chunk_count": inserted_chunks,
        },
        "message": "PDF uploaded and indexed." if total_chars else "PDF uploaded, but no selectable text was found. This may be a scanned PDF; OCR is not enabled in this release.",
    }


@app.get("/api/documents/{doc_id}")
def get_document(doc_id: str, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    with db_session() as db:
        row = owned_document(db, doc_id, user["id"])
        chunk_count = db.execute("SELECT COUNT(*) AS n FROM chunks WHERE doc_id=?", (doc_id,)).fetchone()["n"]
        message_count = db.execute("SELECT COUNT(*) AS n FROM messages WHERE doc_id=?", (doc_id,)).fetchone()["n"]
    return {"document": document_json(row) | {"chunk_count": int(chunk_count), "message_count": int(message_count)}}


@app.get("/api/documents/{doc_id}/file")
def get_document_file(doc_id: str, user: dict[str, Any] = Depends(current_user)) -> FileResponse:
    with db_session() as db:
        row = owned_document(db, doc_id, user["id"])
        file_path = Path(row["file_path"])
        filename = row["filename"]
    if not file_path.is_file():
        raise HTTPException(status_code=410, detail="The stored PDF is missing. Please upload it again.")
    return FileResponse(
        file_path,
        media_type="application/pdf",
        filename=filename,
        content_disposition_type="inline",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@app.get("/api/documents/{doc_id}/pages/{page_number}")
def get_page_text(doc_id: str, page_number: int, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    with db_session() as db:
        doc = owned_document(db, doc_id, user["id"])
        if page_number < 1 or page_number > int(doc["page_count"]):
            raise HTTPException(status_code=404, detail="Page not found.")
        rows = db.execute("SELECT text FROM chunks WHERE doc_id=? AND page_number=? ORDER BY chunk_index", (doc_id, page_number)).fetchall()
    return {"page": page_number, "text": "\n\n".join(row["text"] for row in rows)}


@app.get("/api/documents/{doc_id}/messages")
def list_messages(doc_id: str, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    with db_session() as db:
        owned_document(db, doc_id, user["id"])
        rows = db.execute("SELECT * FROM messages WHERE doc_id=? AND user_id=? ORDER BY id", (doc_id, user["id"])).fetchall()
    messages = []
    for row in rows:
        try:
            sources = json.loads(row["sources_json"] or "[]")
        except json.JSONDecodeError:
            sources = []
        messages.append({
            "id": int(row["id"]), "role": row["role"], "content": row["content"],
            "sources": sources, "answer_mode": row["answer_mode"], "created_at": row["created_at"],
        })
    return {"messages": messages}


@app.post("/api/documents/{doc_id}/ask")
async def ask_document(doc_id: str, payload: AskPayload, user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    question = payload.question.strip()
    if len(question) < 3:
        raise HTTPException(status_code=422, detail="Please enter a more specific question.")
    with db_session() as db:
        doc = owned_document(db, doc_id, user["id"])
        if doc["status"] == "needs_ocr":
            raise HTTPException(status_code=422, detail="This PDF has no selectable text. OCR support is not enabled, so it cannot be searched yet.")
        passages = retrieve(db, user["id"], doc_id, question)
    answer, mode, note = await generate_answer(question, passages)
    sources: list[dict[str, Any]] = []
    seen_pages: set[int] = set()
    for passage in passages:
        page = int(passage["page"])
        if page in seen_pages:
            continue
        seen_pages.add(page)
        excerpt = re.sub(r"\s+", " ", passage["text"]).strip()
        sources.append({"page": page, "excerpt": excerpt[:440], "chunk_id": int(passage["chunk_id"])})
        if len(sources) >= 5:
            break
    with db_session() as db:
        owned_document(db, doc_id, user["id"])
        db.execute(
            "INSERT INTO messages(doc_id,user_id,role,content,sources_json,answer_mode) VALUES(?,?,?,?,?,?)",
            (doc_id, user["id"], "user", question, "[]", "user"),
        )
        cursor = db.execute(
            "INSERT INTO messages(doc_id,user_id,role,content,sources_json,answer_mode) VALUES(?,?,?,?,?,?)",
            (doc_id, user["id"], "assistant", answer, json.dumps(sources, ensure_ascii=False), mode),
        )
        message_id = int(cursor.lastrowid)
    return {
        "id": message_id,
        "question": question,
        "answer": answer,
        "answer_mode": mode,
        "note": note,
        "sources": sources,
        "created_at": utc_now(),
    }


@app.delete("/api/documents/{doc_id}/messages")
def clear_messages(doc_id: str, user: dict[str, Any] = Depends(current_user)) -> dict[str, str]:
    with db_session() as db:
        owned_document(db, doc_id, user["id"])
        db.execute("DELETE FROM messages WHERE doc_id=? AND user_id=?", (doc_id, user["id"]))
    return {"message": "Conversation cleared."}


@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: str, user: dict[str, Any] = Depends(current_user)) -> dict[str, str]:
    with db_session() as db:
        doc = owned_document(db, doc_id, user["id"])
        file_path = Path(doc["file_path"])
        db.execute("DELETE FROM chunk_search WHERE doc_id=? AND user_id=?", (doc_id, user["id"]))
        db.execute("DELETE FROM documents WHERE id=? AND user_id=?", (doc_id, user["id"]))
    file_path.unlink(missing_ok=True)
    return {"message": "Document deleted."}


@app.get("/api/config")
def public_config() -> dict[str, Any]:
    return {
        "app_name": settings.app_name,
        "llm_provider": settings.llm_provider,
        "max_upload_mb": settings.max_upload_mb,
        "max_pdf_pages": settings.max_pdf_pages,
        "registration_enabled": settings.allow_registration,
    }
