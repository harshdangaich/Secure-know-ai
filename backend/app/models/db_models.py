from datetime import datetime
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


class UserRole(str, Enum):
    admin = "admin"
    user = "user"


class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(unique=True, index=True)
    hashed_password: str
    role: UserRole = Field(default=UserRole.user)
    preferred_locale: str = Field(default="")
    disabled: bool = Field(default=False)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class DocumentRecord(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    filename: str
    stored_path: str
    mime: str = ""
    source: str = Field(default="upload")  # upload | sync
    checksum: str = ""
    indexed: bool = Field(default=False)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class DocumentChunk(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    document_id: int = Field(foreign_key="documentrecord.id")
    chunk_index: int = 0
    content: str = ""


class ChatSession(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id")
    title: str = Field(default="New chat")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class ChatMessage(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: int = Field(foreign_key="chatsession.id")
    role: str  # user | assistant | system
    content: str
    locale: str = Field(default="")
    created_at: datetime = Field(default_factory=datetime.utcnow)


class RagConfig(SQLModel, table=True):
    """Singleton row id=1 for RAG and UI-tunable knobs."""

    id: int = Field(default=1, primary_key=True)
    chunk_size: int = Field(default=512)
    chunk_overlap: int = Field(default=64)
    top_k: int = Field(default=8)
    temperature: float = Field(default=0.35)
    max_context_chars: int = Field(default=12000)
    enable_translation: bool = Field(default=True)
    ingestion_enabled: bool = Field(default=True)
    sync_simulate_sharepoint: bool = Field(default=True)
    embedding_model_override: str = Field(default="")
    llm_model_override: str = Field(default="")
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class SystemKv(SQLModel, table=True):
    """Arbitrary persisted config."""

    key: str = Field(primary_key=True)
    value: str = ""
