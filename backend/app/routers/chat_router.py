from __future__ import annotations

import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from langchain_openai import ChatOpenAI
from pydantic import BaseModel
from sqlalchemy import asc, desc
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import get_settings
from app.deps import get_current_user, get_db
from app.database import get_session_factory
from app.models.db_models import ChatMessage, ChatSession, User
from app.schemas.chat import ChatSessionOut, StreamChatRequest
from app.services.rag_config_service import ensure_rag_config
from app.services.rag_orchestration import rag_chain_astream
from app.services.translation import TranslationService

router = APIRouter(prefix="/api/chat", tags=["chat"])


def resolve_locale(req_locale: str | None, user: User, default_locale: str) -> str:
    if req_locale and req_locale.strip():
        return req_locale.strip()
    if user.preferred_locale and user.preferred_locale.strip():
        return user.preferred_locale.strip()
    return default_locale


@router.get("/sessions", response_model=list[ChatSessionOut])
async def list_sessions(user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    res = await session.execute(
        select(ChatSession).where(ChatSession.user_id == user.id).order_by(desc(ChatSession.updated_at))
    )
    return list(res.scalars().all())[:100]


@router.post("/sessions", response_model=ChatSessionOut)
async def create_session(user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    s = ChatSession(user_id=user.id, title="New chat")
    session.add(s)
    await session.commit()
    await session.refresh(s)
    return s


class ChatMessageDTO(BaseModel):
    id: int
    role: str
    content: str

    model_config = {"from_attributes": True}


class HistoryResponse(BaseModel):
    messages: list[ChatMessageDTO]


@router.get("/sessions/{session_id}", response_model=HistoryResponse)
async def history(
    session_id: int,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    sess = await session.get(ChatSession, session_id)
    if sess is None or sess.user_id != user.id:
        raise HTTPException(status_code=404, detail="Session not found")

    stmt = (
        select(ChatMessage)
        .where(ChatMessage.session_id == sess.id)
        .order_by(asc(ChatMessage.created_at))
    )
    res = await session.execute(stmt)
    msgs = res.scalars().all()
    return HistoryResponse(messages=[ChatMessageDTO.model_validate(m) for m in msgs])


@router.post("/stream")
async def stream_answer(
    request: Request,
    payload: StreamChatRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    holder: dict | None = getattr(request.app.state, "vec_holder", None)
    settings = get_settings()

    if not settings.dev_mock_llm and (holder is None or holder.get("vec") is None):
        raise HTTPException(status_code=500, detail="Vector store unavailable")

    vec = None if settings.dev_mock_llm else holder.get("vec")

    if not settings.dev_mock_llm and not settings.inference_api_key():
        raise HTTPException(
            status_code=503,
            detail="No LLM configured. Set OPENAI_API_KEY or OPENAI_COMPATIBLE_BASE_URL "
            "(Ollama) or DEV_MOCK_LLM=true.",
        )

    rag_cfg = await ensure_rag_config(session)

    sess = None
    if payload.session_id:
        cand = await session.get(ChatSession, payload.session_id)
        if cand is None or cand.user_id != user.id:
            raise HTTPException(status_code=404, detail="Session not found")
        sess = cand
    else:
        title_hint = payload.message.strip().split("\n")[0][:96]
        sess = ChatSession(user_id=user.id, title=title_hint or "Chat")
        session.add(sess)
        await session.commit()
        await session.refresh(sess)

    locale = resolve_locale(payload.locale, user, settings.default_locale)
    translator = TranslationService(settings)

    query_for_retrieval = payload.message.strip()
    if rag_cfg.enable_translation and translator.client is not None and not settings.dev_mock_llm:
        primary = locale.split("-")[0].lower()
        if primary not in {"", "en"}:
            query_for_retrieval = await translator.to_english_query(query_for_retrieval, source_locale=locale)

    user_msg = ChatMessage(session_id=sess.id, role="user", content=payload.message, locale=locale)  # type: ignore[arg-type]
    sess.updated_at = datetime.utcnow()
    session.add(sess)
    session.add(user_msg)
    await session.commit()

    retrieved: list = []
    if vec is not None:
        retrieved = await vec.similarity(query_for_retrieval, rag_cfg.top_k)

    llm_kw: dict[str, object] = {
        "api_key": settings.inference_api_key(),
        "model": rag_cfg.llm_model_override or settings.openai_chat_model,
        "streaming": True,
        "max_retries": 2,
        "timeout": 120,
    }
    if settings.openai_compatible_base_url.strip():
        llm_kw["base_url"] = settings.openai_compatible_base_url.strip()
    llm = None if settings.dev_mock_llm else ChatOpenAI(**llm_kw)

    sess_id_snap = sess.id

    def mock_body() -> str:
        escaped = payload.message.strip()[:420].replace("`", "'")
        return (
            "### Local demo reply (`DEV_MOCK_LLM`)\n\n"
            "**No outbound API calls** · retrieval is skipped in this mode.\n\n"
            f"Your prompt:\n\n> {escaped}\n\n"
            "To exercise full RAG for **free**, run **Ollama** locally and set **`OPENAI_COMPATIBLE_BASE_URL`** "
            "`http://localhost:11434/v1` with chat + embedding pulls (see **`.env.example`**).\n"
        )

    async def event_iterator():  # noqa: WPS430
        pieces: list[str] = []
        try:
            yield f'data: {json.dumps({"type": "session", "session_id": sess_id_snap})}\n\n'
            if settings.dev_mock_llm or llm is None:
                assembled = mock_body()
                step = max(24, len(assembled) // 24)
                for i in range(0, len(assembled), step):
                    piece = assembled[i : i + step]
                    pieces.append(piece)
                    yield f'data: {json.dumps({"type": "delta", "token": piece})}\n\n'
            else:
                async for piece in rag_chain_astream(
                    llm,
                    query_for_retrieval,
                    retrieved,
                    rag_cfg,
                    audience_locale_code=locale,
                ):
                    pieces.append(piece)
                    yield f'data: {json.dumps({"type": "delta", "token": piece})}\n\n'

            assembled = "".join(pieces)

            factory = get_session_factory()
            async with factory() as s2:
                am = ChatMessage(session_id=sess_id_snap, role="assistant", content=assembled, locale=locale)
                cs = await s2.get(ChatSession, sess_id_snap)
                if cs:
                    cs.updated_at = datetime.utcnow()
                    s2.add(cs)
                s2.add(am)
                await s2.commit()

            yield f'data: {json.dumps({"type": "done", "content": assembled})}\n\n'
        except Exception as exc:
            yield f'data: {json.dumps({"type": "error", "message": str(exc)})}\n\n'

    return StreamingResponse(event_iterator(), media_type="text/event-stream")
