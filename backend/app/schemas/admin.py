from datetime import datetime
from pydantic import BaseModel, Field


class RagConfigUpdate(BaseModel):
    chunk_size: int | None = Field(default=None, ge=128, le=4096)
    chunk_overlap: int | None = Field(default=None, ge=0, le=1024)
    top_k: int | None = Field(default=None, ge=1, le=50)
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_context_chars: int | None = Field(default=None, ge=1000, le=100000)
    enable_translation: bool | None = None
    ingestion_enabled: bool | None = None
    sync_simulate_sharepoint: bool | None = None
    embedding_model_override: str | None = None
    llm_model_override: str | None = None


class RagConfigOut(BaseModel):
    id: int
    chunk_size: int
    chunk_overlap: int
    top_k: int
    temperature: float
    max_context_chars: int
    enable_translation: bool
    ingestion_enabled: bool
    sync_simulate_sharepoint: bool
    embedding_model_override: str
    llm_model_override: str
    updated_at: datetime

    class Config:
        from_attributes = True


class DocumentOut(BaseModel):
    id: int
    filename: str
    mime: str
    source: str
    indexed: bool
    created_at: datetime

    class Config:
        from_attributes = True
