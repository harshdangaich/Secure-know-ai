from pydantic import BaseModel, Field


class StreamChatRequest(BaseModel):
    session_id: int | None = None
    message: str = Field(min_length=1, max_length=32000)
    locale: str | None = Field(
        default=None,
        description="BCP-47 style code, e.g. en, es, hi. Empty uses user preference or default.",
    )


class ChatMessageIn(BaseModel):
    role: str
    content: str


class ChatSessionOut(BaseModel):
    id: int
    title: str

    class Config:
        from_attributes = True
