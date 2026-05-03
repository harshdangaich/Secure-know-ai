from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Secure Know AI"
    secret_key: str = "change-me-in-production-use-openssl-rand-hex-32"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24

    database_url: str = "sqlite+aiosqlite:///./data/app.db"
    uploads_dir: str = "./data/uploads"
    sync_source_dir: str = "./data/sync_source"
    vector_backend: str = "weaviate"  # weaviate | faiss

    weaviate_url: str = "http://localhost:8080"
    weaviate_grpc_port: int = 50051
    weaviate_api_key: str = ""
    weaviate_collection: str = "SecureKnow_chunks"

    openai_api_key: str = ""
    # When set (e.g. http://localhost:11434/v1 for Ollama), Chat + embeddings hit that OpenAI-compatible server.
    # You can leave OPENAI_API_KEY empty and use OPENAI_COMPATIBLE_DUMMY_KEY instead.
    openai_compatible_base_url: str = ""
    openai_compatible_dummy_key: str = "local-dummy-not-secret"
    # Set for local embedders whose vector size differs (e.g. 768 for nomic-embed-text on Ollama).
    embedding_dimensions_override: int = 0

    openai_chat_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"

    # UI / API smoke-test: no outbound LLM, no vector index. Ingestion and real RAG are disabled.
    dev_mock_llm: bool = False

    default_locale: str = "en"

    ingest_cron: str = "*/15 * * * *"  # every 15 min

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    def cors_list(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]

    def use_real_vectors(self) -> bool:
        if self.dev_mock_llm:
            return False
        return bool(self.openai_api_key.strip() or self.openai_compatible_base_url.strip())

    def inference_api_key(self) -> str:
        if self.dev_mock_llm:
            return ""
        if self.openai_api_key.strip():
            return self.openai_api_key
        if self.openai_compatible_base_url.strip():
            return self.openai_compatible_dummy_key or "local-dummy-not-secret"
        return ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
