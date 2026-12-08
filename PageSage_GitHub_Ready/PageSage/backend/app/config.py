from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "PageSage")
    environment: str = os.getenv("ENVIRONMENT", "development")
    secret_key: str = os.getenv("SECRET_KEY", "")
    data_dir: Path = Path(os.getenv("DATA_DIR", "/app/data"))
    database_path: Path = Path(os.getenv("DATABASE_PATH", "/app/data/pagesage.db"))
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "20"))
    max_pdf_pages: int = int(os.getenv("MAX_PDF_PAGES", "200"))
    max_extracted_chars: int = int(os.getenv("MAX_EXTRACTED_CHARS", "2000000"))
    chunk_size: int = int(os.getenv("CHUNK_SIZE", "1200"))
    chunk_overlap: int = int(os.getenv("CHUNK_OVERLAP", "180"))
    llm_provider: str = os.getenv("LLM_PROVIDER", "extractive").strip().lower()
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
    openai_base_url: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://ollama:11434")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "llama3.2")
    cors_origins: str = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:8080")
    allow_registration: bool = _bool("ALLOW_REGISTRATION", True)
    secure_cookies: bool = _bool("SECURE_COOKIES", False)

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def production(self) -> bool:
        return self.environment.lower() == "production"


settings = Settings()


def validate_settings() -> None:
    if settings.production:
        if len(settings.secret_key) < 32 or settings.secret_key in {"change-me", "changeme", "development-secret"}:
            raise RuntimeError("Production requires a SECRET_KEY with at least 32 characters.")
        if settings.max_upload_mb < 1 or settings.max_upload_mb > 100:
            raise RuntimeError("MAX_UPLOAD_MB must be between 1 and 100.")
    if settings.llm_provider not in {"extractive", "openai", "ollama"}:
        raise RuntimeError("LLM_PROVIDER must be extractive, openai, or ollama.")
    if settings.llm_provider == "openai" and not settings.openai_api_key:
        raise RuntimeError("LLM_PROVIDER=openai requires OPENAI_API_KEY.")
