"""Application settings loaded from environment / .env file."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# contextforge/ root (three levels up from backend/app/core/config.py)
ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Core ---
    contextforge_env: str = "development"
    contextforge_secret_key: str = "dev-secret-change-me-0123456789abcdef"
    contextforge_access_token_expire_minutes: int = 60
    contextforge_database_url: str = f"sqlite:///{ROOT_DIR / 'data' / 'runtime' / 'contextforge.db'}"

    # --- LLM ---
    contextforge_llm_provider: str = "mock"  # mock | anthropic
    anthropic_api_key: str = ""
    contextforge_anthropic_model: str = "claude-sonnet-4-5"
    contextforge_prompt_version: str = "v1"

    # --- Retrieval ---
    contextforge_embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    contextforge_reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    contextforge_dense_candidates: int = 20
    contextforge_sparse_candidates: int = 20
    contextforge_fused_candidates: int = 20
    contextforge_rerank_top_k: int = 5
    contextforge_chunk_size_tokens: int = 500
    contextforge_chunk_overlap_tokens: int = 80
    contextforge_context_token_budget: int = 3000

    # Evidence sufficiency floors (documented heuristics, tune via evaluation)
    contextforge_min_dense_score: float = 0.20  # cosine below this = not evidence
    contextforge_min_rerank_score: float = 0.0  # cross-encoder below 0 = irrelevant

    # --- Storage ---
    contextforge_data_dir: str = str(ROOT_DIR / "data")
    contextforge_max_upload_mb: int = 50

    # --- Security ---
    contextforge_cors_origins: str = "http://localhost:5173,http://localhost:3000"
    contextforge_rate_limit_per_minute: int = 120

    # --- MCP ---
    contextforge_mcp_demo_workspace: str = "demo"

    # --- Derived paths ---
    @property
    def data_dir(self) -> Path:
        p = Path(self.contextforge_data_dir)
        if not p.is_absolute():
            p = ROOT_DIR / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def uploads_dir(self) -> Path:
        p = self.data_dir / "uploads"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def indexes_dir(self) -> Path:
        p = self.data_dir / "indexes"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def runtime_dir(self) -> Path:
        p = self.data_dir / "runtime"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.contextforge_cors_origins.split(",") if o.strip()]

    @property
    def effective_llm_provider(self) -> str:
        """Anthropic only when a key exists; otherwise force mock (clearly labelled)."""
        provider = self.contextforge_llm_provider.lower().strip()
        if provider == "anthropic" and not self.anthropic_api_key:
            return "mock"
        return provider


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
