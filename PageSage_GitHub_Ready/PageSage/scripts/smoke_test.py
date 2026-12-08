#!/usr/bin/env python3
"""Run a small real HTTP flow against a started PageSage API/web deployment."""
from __future__ import annotations

import argparse
import uuid
from pathlib import Path

import httpx


def main() -> int:
    parser = argparse.ArgumentParser(description="PageSage HTTP smoke test")
    parser.add_argument("--base-url", default="http://localhost:8080", help="Web base URL or API base URL")
    parser.add_argument("--sample", default=str(Path(__file__).resolve().parents[1] / "samples" / "sample-research-brief.pdf"))
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    sample = Path(args.sample)
    if not sample.is_file():
        raise SystemExit(f"Sample PDF not found: {sample}")

    with httpx.Client(base_url=base, timeout=30) as client:
        health = client.get("/api/health")
        health.raise_for_status()
        identity = uuid.uuid4().hex[:10]
        account = client.post("/api/auth/register", json={
            "email": f"smoke-{identity}@example.test",
            "name": "PageSage Smoke Test",
            "password": f"Smoke-{identity}-Pass!",
        })
        account.raise_for_status()
        token = account.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        with sample.open("rb") as handle:
            uploaded = client.post("/api/documents", headers=headers, files={"file": (sample.name, handle, "application/pdf")})
        uploaded.raise_for_status()
        document = uploaded.json()["document"]
        doc_id = document["id"]
        try:
            answer = client.post(f"/api/documents/{doc_id}/ask", headers=headers, json={
                "question": "What should citation precision measure?"
            })
            answer.raise_for_status()
            result = answer.json()
            if not any(source["page"] == 2 for source in result["sources"]):
                raise RuntimeError(f"Expected a source reference to page 2; got {result['sources']}")
            preview = client.get(f"/api/documents/{doc_id}/file", headers=headers)
            preview.raise_for_status()
            if not preview.content.startswith(b"%PDF-"):
                raise RuntimeError("The protected PDF preview did not return a PDF file.")
            history = client.get(f"/api/documents/{doc_id}/messages", headers=headers)
            history.raise_for_status()
            if len(history.json()["messages"]) != 2:
                raise RuntimeError("The user/assistant message pair was not persisted.")
            print("PageSage smoke test: PASS")
            print(f"  Document: {document['title']} ({document['page_count']} pages)")
            print(f"  Answer mode: {result['answer_mode']}")
            print(f"  Cited pages: {[source['page'] for source in result['sources']]}")
            print("  Protected PDF preview: OK")
            print("  Conversation persistence: OK")
        finally:
            client.delete(f"/api/documents/{doc_id}", headers=headers)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
