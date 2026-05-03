"""Simulated SharePoint sync — periodic scan of `sync_source_dir`."""

from __future__ import annotations

from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import Settings
from app.database import get_engine
from app.models.db_models import DocumentRecord
from app.services.ingestion_service import ALLOWED_EXTENSIONS, file_checksum, ingest_file_to_vector
from app.services.rag_config_service import ensure_rag_config


def cron_trigger(expression: str) -> CronTrigger:
    try:
        return CronTrigger.from_crontab(expression)
    except Exception:
        return CronTrigger(minute="*/30")


async def sync_folder_job(settings: Settings, vector) -> None:  # noqa: ANN001
    if not settings.use_real_vectors():
        return

    factory = async_sessionmaker(bind=get_engine(), class_=AsyncSession, expire_on_commit=False)

    async with factory() as session:
        rag = await ensure_rag_config(session)
        if not rag.ingestion_enabled or not rag.sync_simulate_sharepoint:
            return

    base = Path(settings.sync_source_dir)
    base.mkdir(parents=True, exist_ok=True)

    for fp in sorted(base.glob("**/*")):
        if not fp.is_file():
            continue
        if fp.suffix.lower() not in ALLOWED_EXTENSIONS:
            continue
        checksum = file_checksum(fp)

        async with factory() as session:
            res = await session.execute(
                select(DocumentRecord).where(
                    DocumentRecord.stored_path == str(fp.resolve()),
                    DocumentRecord.source == "sync",
                )
            )
            rec = res.scalars().first()
            if rec is None:
                rec = DocumentRecord(
                    filename=fp.name,
                    stored_path=str(fp.resolve()),
                    mime="",
                    source="sync",
                    checksum=checksum,
                )
                session.add(rec)
            else:
                if rec.checksum == checksum and rec.indexed:
                    continue
                rec.checksum = checksum
                rec.filename = fp.name
                session.add(rec)

            await session.commit()
            await session.refresh(rec)

        async with factory() as session:
            refreshed = await session.get(DocumentRecord, rec.id)  # type: ignore[arg-type]
            rag = await ensure_rag_config(session)
            if refreshed is None:
                continue
            await ingest_file_to_vector(session, vector, rag=rag, record=refreshed)


def schedule_sync(scheduler: AsyncIOScheduler, settings: Settings, vector_holder: dict) -> None:
    trig = cron_trigger(settings.ingest_cron)

    async def job() -> None:
        vec = vector_holder.get("vec")
        if vec is None:
            return
        await sync_folder_job(settings, vec)

    scheduler.add_job(job, trigger=trig, id="simulate_sharepoint_sync", replace_existing=True, max_instances=1)
