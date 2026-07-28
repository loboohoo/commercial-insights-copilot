"""
Centralised settings loaded from environment variables / .env file.
All other modules import `settings` from here.
"""
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── LLM ──────────────────────────────────────────────────────────────────
    llm_provider: str = "mock"          # gemini | ollama | mock
    gemini_api_key: str = ""
    gemini_model: str = "gemini-1.5-flash"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"

    # ── Database ──────────────────────────────────────────────────────────────
    db_path: Path = Path("./data/crm.db")

    # ── Upload ────────────────────────────────────────────────────────────────
    upload_dir: Path = Path("./uploads")
    upload_ttl_seconds: int = 3600
    max_upload_bytes: int = 52_428_800  # 50 MB

    # ── API ───────────────────────────────────────────────────────────────────
    backend_url: str = "http://localhost:8000"


settings = Settings()

# Ensure required directories exist at import time
settings.db_path.parent.mkdir(parents=True, exist_ok=True)
settings.upload_dir.mkdir(parents=True, exist_ok=True)
