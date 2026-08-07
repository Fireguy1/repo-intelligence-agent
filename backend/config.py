# backend/config.py

from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv
load_dotenv()

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # ignore unrelated env vars instead of erroring
    )

    # ── SQLite (SQL tool's seeded structured data only) ──
    sqlite_db_path: str = "./backend/data/repo_agent.db"

    # ── LLM ────────────────────────────────────────────────
    gemini_api_key: str

    # ── GitHub ──────────────────────────────────────────────
    github_token: str
    github_repo: str  # format: "owner/repo"

    # ── Chroma (local/embedded) ─────────────────────────────
    chroma_persist_dir: str = "./chroma_code_index"

    # ── LangSmith ─────────────────────────────────────────
    langchain_tracing_v2: bool = True
    langchain_api_key: str
    langchain_project: str = "repo-intelligence-agent"

    # ── Auth (used starting Phase 11) ──────────────────────
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60


settings = Settings()