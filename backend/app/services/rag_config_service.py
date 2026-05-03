from datetime import datetime

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.db_models import RagConfig


async def ensure_rag_config(session: AsyncSession) -> RagConfig:
    cfg = await session.get(RagConfig, 1)
    if cfg is None:
        cfg = RagConfig(id=1)
        session.add(cfg)
        await session.commit()
        await session.refresh(cfg)
    return cfg


async def get_rag_config(session: AsyncSession) -> RagConfig:
    return await ensure_rag_config(session)


async def patch_rag_config(session: AsyncSession, **updates) -> RagConfig:
    cfg = await ensure_rag_config(session)
    allowed = set(RagConfig.model_fields.keys()) - {"id"}
    for k, v in updates.items():
        if k in allowed:
            setattr(cfg, k, v)
    cfg.updated_at = datetime.utcnow()
    session.add(cfg)
    await session.commit()
    await session.refresh(cfg)
    return cfg


async def ingestion_allowed(session: AsyncSession) -> bool:
    cfg = await ensure_rag_config(session)
    return cfg.ingestion_enabled
