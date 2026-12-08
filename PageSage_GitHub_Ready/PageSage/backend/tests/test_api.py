from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from conftest import make_pdf


def test_health_is_public(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_register_and_me(client: TestClient, registered_user, auth_headers):
    me = client.get("/api/auth/me", headers=auth_headers)
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "reader@example.com"
    assert me.json()["user"]["name"] == "Reader"


def test_registration_rejects_duplicate_email(client: TestClient, registered_user):
    response = client.post("/api/auth/register", json={"email": "READER@example.com", "password": "another-password", "name": "Duplicate"})
    assert response.status_code == 409


def test_login_and_wrong_password(client: TestClient, registered_user):
    ok = client.post("/api/auth/login", json={"email": "reader@example.com", "password": "strong-password-123"})
    bad = client.post("/api/auth/login", json={"email": "reader@example.com", "password": "incorrect-password"})
    assert ok.status_code == 200 and ok.json()["access_token"]
    assert bad.status_code == 401


def test_protected_routes_require_auth(client: TestClient):
    assert client.get("/api/documents").status_code == 401
    assert client.get("/api/stats").status_code == 401


def test_upload_rejects_non_pdf(client: TestClient, auth_headers):
    response = client.post("/api/documents", headers=auth_headers, files={"file": ("bad.pdf", b"not a pdf", "application/pdf")})
    assert response.status_code == 415


def test_upload_and_list_document(client: TestClient, auth_headers, uploaded_document):
    assert uploaded_document["page_count"] == 2
    assert uploaded_document["status"] == "ready"
    docs = client.get("/api/documents", headers=auth_headers).json()["documents"]
    assert len(docs) == 1
    assert docs[0]["id"] == uploaded_document["id"]
    assert docs[0]["title"] == "research"


def test_duplicate_pdf_is_rejected(client: TestClient, auth_headers, uploaded_document, tmp_path: Path):
    stored = (tmp_path / "data" / "uploads" / f"{uploaded_document['id']}.pdf").read_bytes()
    response = client.post("/api/documents", headers=auth_headers, files={"file": ("same.pdf", stored, "application/pdf")})
    assert response.status_code == 409


def test_upload_preview_and_page_text(client: TestClient, auth_headers, uploaded_document):
    doc_id = uploaded_document["id"]
    pdf = client.get(f"/api/documents/{doc_id}/file", headers=auth_headers)
    page = client.get(f"/api/documents/{doc_id}/pages/1", headers=auth_headers)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert b"%PDF" in pdf.content[:20]
    assert page.status_code == 200
    assert "retrieval stage" in page.json()["text"].lower()


def test_page_out_of_range(client: TestClient, auth_headers, uploaded_document):
    response = client.get(f"/api/documents/{uploaded_document['id']}/pages/99", headers=auth_headers)
    assert response.status_code == 404


def test_question_returns_page_citations_and_persists_messages(client: TestClient, auth_headers, uploaded_document):
    doc_id = uploaded_document["id"]
    response = client.post(f"/api/documents/{doc_id}/ask", headers=auth_headers, json={"question": "What does the retrieval stage identify?"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert "retrieval stage" in result["answer"].lower()
    assert result["answer_mode"] == "extractive"
    assert result["sources"] and result["sources"][0]["page"] == 1
    assert "[p. 1]" in result["answer"]
    history = client.get(f"/api/documents/{doc_id}/messages", headers=auth_headers).json()["messages"]
    assert [message["role"] for message in history] == ["user", "assistant"]


def test_no_matching_passage_is_honest(client: TestClient, auth_headers, uploaded_document):
    response = client.post(f"/api/documents/{uploaded_document['id']}/ask", headers=auth_headers, json={"question": "What is the secret moon cheese formula?"})
    assert response.status_code == 200
    assert "couldn't find" in response.json()["answer"].lower()
    assert response.json()["sources"] == []


def test_short_question_rejected(client: TestClient, auth_headers, uploaded_document):
    response = client.post(f"/api/documents/{uploaded_document['id']}/ask", headers=auth_headers, json={"question": "ok"})
    assert response.status_code == 422


def test_clear_conversation(client: TestClient, auth_headers, uploaded_document):
    doc_id = uploaded_document["id"]
    client.post(f"/api/documents/{doc_id}/ask", headers=auth_headers, json={"question": "What does citation precision measure?"})
    deleted = client.delete(f"/api/documents/{doc_id}/messages", headers=auth_headers)
    history = client.get(f"/api/documents/{doc_id}/messages", headers=auth_headers).json()["messages"]
    assert deleted.status_code == 200
    assert history == []


def test_dashboard_stats(client: TestClient, auth_headers, uploaded_document):
    client.post(f"/api/documents/{uploaded_document['id']}/ask", headers=auth_headers, json={"question": "What is citation precision?"})
    stats = client.get("/api/stats", headers=auth_headers).json()
    assert stats["documents"] == 1
    assert stats["pages"] == 2
    assert stats["questions"] == 1


def test_cross_account_document_access_is_hidden(client: TestClient, auth_headers, uploaded_document):
    second = client.post("/api/auth/register", json={"email": "other@example.com", "name": "Other", "password": "another-strong-password"}).json()
    other_headers = {"Authorization": f"Bearer {second['access_token']}"}
    doc_id = uploaded_document["id"]
    assert client.get(f"/api/documents/{doc_id}", headers=other_headers).status_code == 404
    assert client.get(f"/api/documents/{doc_id}/file", headers=other_headers).status_code == 404
    assert client.get(f"/api/documents/{doc_id}/messages", headers=other_headers).status_code == 404
    assert client.delete(f"/api/documents/{doc_id}", headers=other_headers).status_code == 404


def test_delete_document_removes_file_and_library_entry(client: TestClient, auth_headers, uploaded_document, tmp_path):
    doc_id = uploaded_document["id"]
    path = tmp_path / "data" / "uploads" / f"{doc_id}.pdf"
    assert path.exists()
    response = client.delete(f"/api/documents/{doc_id}", headers=auth_headers)
    assert response.status_code == 200
    assert not path.exists()
    assert client.get(f"/api/documents/{doc_id}", headers=auth_headers).status_code == 404
    assert client.get("/api/documents", headers=auth_headers).json()["documents"] == []


def test_document_duplicate_is_per_user(client: TestClient, auth_headers, uploaded_document, tmp_path: Path):
    second = client.post("/api/auth/register", json={"email": "other2@example.com", "name": "Other", "password": "another-strong-password"}).json()
    other_headers = {"Authorization": f"Bearer {second['access_token']}"}
    stored = (tmp_path / "data" / "uploads" / f"{uploaded_document['id']}.pdf").read_bytes()
    response = client.post("/api/documents", headers=other_headers, files={"file": ("research.pdf", stored, "application/pdf")})
    assert response.status_code == 201


def test_oversized_upload_rejected(client: TestClient, auth_headers):
    data = b"%PDF-1.4\n" + (b"x" * (1024 * 1024 + 100))
    response = client.post("/api/documents", headers=auth_headers, files={"file": ("huge.pdf", data, "application/pdf")})
    assert response.status_code == 413


def test_scanned_or_image_only_pdf_is_marked_needs_ocr(client: TestClient, auth_headers):
    data = make_pdf([""])
    response = client.post("/api/documents", headers=auth_headers, files={"file": ("image-only.pdf", data, "application/pdf")})
    assert response.status_code == 201
    doc = response.json()["document"]
    assert doc["status"] == "needs_ocr"
    ask = client.post(f"/api/documents/{doc['id']}/ask", headers=auth_headers, json={"question": "What does this document say?"})
    assert ask.status_code == 422


def test_invalid_access_token_rejected(client: TestClient):
    response = client.get("/api/documents", headers={"Authorization": "Bearer forged.token.signature"})
    assert response.status_code == 401


def test_summary_prompt_samples_across_pages(client: TestClient, auth_headers, uploaded_document):
    response = client.post(
        f"/api/documents/{uploaded_document['id']}/ask",
        headers=auth_headers,
        json={"question": "Give me an overview of this document."},
    )
    assert response.status_code == 200
    result = response.json()
    assert "concise overview" in result["answer"].lower()
    assert {source["page"] for source in result["sources"]} == {1, 2}
    assert "[p. 1]" in result["answer"] and "[p. 2]" in result["answer"]


def test_provider_failure_falls_back_to_grounded_passages(client: TestClient, auth_headers, uploaded_document, monkeypatch):
    import asyncio
    from dataclasses import replace
    from app import config, llm

    fallback_settings = replace(config.settings, llm_provider="ollama", ollama_base_url="http://127.0.0.1:1", ollama_model="test")
    monkeypatch.setattr(llm, "settings", fallback_settings)
    passages = [{"chunk_id": 1, "page": 1, "text": "The retrieval stage identifies passages that are relevant to a user's question and makes those passages available as evidence.", "score": 1.0}]
    answer, mode, note = asyncio.run(llm.generate_answer("What does retrieval identify?", passages))
    assert mode == "extractive_fallback"
    assert "retrieval stage" in answer.lower()
    assert "unavailable" in note.lower()


def test_upload_exceeding_page_limit_is_rejected(client: TestClient, auth_headers):
    data = make_pdf([f"This is a selectable text page number {i}." for i in range(21)])
    response = client.post("/api/documents", headers=auth_headers, files={"file": ("many-pages.pdf", data, "application/pdf")})
    assert response.status_code == 413


def test_malformed_pdf_with_pdf_header_is_rejected(client: TestClient, auth_headers):
    response = client.post("/api/documents", headers=auth_headers, files={"file": ("broken.pdf", b"%PDF-1.4\nnot really a PDF", "application/pdf")})
    assert response.status_code == 422


def test_password_protected_pdf_is_rejected(client: TestClient, auth_headers):
    from io import BytesIO
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.encrypt("pdf-password")
    output = BytesIO()
    writer.write(output)
    response = client.post("/api/documents", headers=auth_headers, files={"file": ("locked.pdf", output.getvalue(), "application/pdf")})
    assert response.status_code == 422
    assert "password-protected" in response.json()["detail"].lower()


def test_windows_filename_is_normalized_to_basename(client: TestClient, auth_headers):
    data = make_pdf(["Filename normalization should preserve this document's page text."])
    response = client.post("/api/documents", headers=auth_headers, files={"file": (r"C:\\Users\\Public\\safe.pdf", data, "application/pdf")})
    assert response.status_code == 201
    assert response.json()["document"]["filename"] == "safe.pdf"
