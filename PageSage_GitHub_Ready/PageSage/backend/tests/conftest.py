from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient

from app import config, db, llm, main, security


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    test_settings = replace(
        config.settings,
        environment="test",
        secret_key="test-secret-key-that-is-long-enough-for-unit-tests",
        data_dir=tmp_path / "data",
        database_path=tmp_path / "data" / "test.db",
        max_upload_mb=1,
        max_pdf_pages=20,
        max_extracted_chars=300_000,
        llm_provider="extractive",
        openai_api_key="",
        cors_origins="http://testserver",
        allow_registration=True,
    )
    monkeypatch.setattr(config, "settings", test_settings)
    monkeypatch.setattr(db, "settings", test_settings)
    monkeypatch.setattr(llm, "settings", test_settings)
    monkeypatch.setattr(main, "settings", test_settings)
    monkeypatch.setattr(security, "settings", test_settings)
    with TestClient(main.app) as test_client:
        yield test_client


def make_pdf(text_pages: list[str] | None = None) -> bytes:
    from io import BytesIO
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=letter)
    for text in (text_pages or [
        "PageSage test research document. The retrieval stage identifies passages that are relevant to a user's question. The generation stage uses those passages as evidence when composing an answer.",
        "Evaluation note. Citation precision measures whether cited pages actually support the associated claims. A document assistant should preserve original page numbers for every retrieved passage.",
    ]):
        y = 730
        pdf.setFont("Helvetica", 11)
        for sentence in text.split(". "):
            pdf.drawString(55, y, sentence[:100])
            y -= 24
        pdf.showPage()
    pdf.save()
    return output.getvalue()


@pytest.fixture()
def registered_user(client: TestClient):
    response = client.post("/api/auth/register", json={"email": "reader@example.com", "name": "Reader", "password": "strong-password-123"})
    assert response.status_code == 200
    return response.json()


@pytest.fixture()
def auth_headers(registered_user):
    return {"Authorization": f"Bearer {registered_user['access_token']}"}


@pytest.fixture()
def uploaded_document(client: TestClient, auth_headers):
    from conftest import make_pdf
    response = client.post("/api/documents", headers=auth_headers, files={"file": ("research.pdf", make_pdf(), "application/pdf")})
    assert response.status_code == 201, response.text
    return response.json()["document"]
