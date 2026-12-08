from __future__ import annotations

from dataclasses import replace

import pytest

from app import config, llm
from app.chunking import split_page
from app.security import create_access_token, decode_access_token, hash_password, verify_password


def test_chunker_preserves_text_with_overlap():
    source = "Alpha paragraph describes evidence and citation accuracy. " * 30
    chunks = split_page(source, size=320, overlap=70)
    assert len(chunks) > 2
    assert all(len(chunk) <= 320 for chunk in chunks)
    assert all(chunk.strip() for chunk in chunks)
    assert chunks[0][:30] in source


def test_chunker_rejects_invalid_overlap():
    with pytest.raises(ValueError):
        split_page("Some source text", size=200, overlap=200)


def test_password_hash_is_salted_and_verified():
    one = hash_password("correct horse battery staple")
    two = hash_password("correct horse battery staple")
    assert one != two
    assert verify_password("correct horse battery staple", one)
    assert not verify_password("wrong password", one)


def test_access_token_signature_and_expiry():
    token = create_access_token(17, lifetime_seconds=60)
    assert decode_access_token(token) == 17
    assert decode_access_token(token + "tampered") is None
    assert decode_access_token(create_access_token(17, lifetime_seconds=-1)) is None


def test_production_requires_real_secret(monkeypatch):
    monkeypatch.setattr(config, "settings", replace(config.settings, environment="production", secret_key="short"))
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        config.validate_settings()


def test_model_citations_are_limited_to_retrieved_pages():
    passages = [{"page": 2}, {"page": 4}]
    answer = llm._enforce_page_citations("Claim from the PDF [p. 2]. Unsupported [p. 99].", passages)
    assert "[p. 2]" in answer
    assert "[p. 99]" not in answer


def test_model_answer_gets_sources_when_it_omits_inline_page_refs():
    answer = llm._enforce_page_citations("This is the grounded answer.", [{"page": 3}, {"page": 5}])
    assert "Sources: [p. 3], [p. 5]" in answer


def test_empty_retrieval_never_calls_optional_llm(monkeypatch):
    import asyncio
    fallback_settings = replace(config.settings, llm_provider="ollama", ollama_base_url="http://127.0.0.1:1")
    monkeypatch.setattr(llm, "settings", fallback_settings)
    answer, mode, note = asyncio.run(llm.generate_answer("What is the moon cheese formula?", []))
    assert mode == "extractive"
    assert "couldn't find" in answer.lower()
    assert "no model was asked" in note.lower()
