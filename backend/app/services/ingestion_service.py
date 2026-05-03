from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from uuid import uuid4

from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.db_models import DocumentChunk, DocumentRecord, RagConfig
from app.services.rag_config_service import ensure_rag_config
from app.services.text_extract import extract_text
from app.services.vector_store import VectorBackend


def file_checksum(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


ALLOWED_EXTENSIONS = {".pdf", ".docx", ".pptx", ".txt", ".md"}


async def _delete_chunks_sql(session: AsyncSession, doc_id: int) -> None:
    res = await session.execute(select(DocumentChunk).where(DocumentChunk.document_id == doc_id))
    for row in res.scalars().all():
        await session.delete(row)
    await session.commit()


async def ingest_file_to_vector(
    session: AsyncSession,
    vec: VectorBackend,
    *,
    rag: RagConfig,
    record: DocumentRecord,
    preprocess_log: dict | None = None,
    path_override: Path | None = None,
) -> tuple[int, str]:
    pre = preprocess_log if preprocess_log is not None else {}
    path = path_override or Path(record.stored_path)
    mime = record.mime or ""
    raw_text = extract_text(path, mime)
    stripped = raw_text.strip()
    pre.update({"characters_in": len(stripped)})
    splitter = RecursiveCharacterTextSplitter(chunk_size=rag.chunk_size, chunk_overlap=rag.chunk_overlap)
    chunks = splitter.split_text(stripped) if stripped else []
    if not chunks:
        record.indexed = False
        session.add(record)
        await session.commit()
        await vec.delete_document_chunks(record.id if record.id is not None else -1)
        return 0, "No extractable text"

    await vec.delete_document_chunks(record.id if record.id is not None else -1)
    await _delete_chunks_sql(session, record.id)

    inserted = len(chunks)
    for idx, content in enumerate(chunks):
        session.add(DocumentChunk(document_id=record.id, chunk_index=idx, content=content))
    session.add(record)
    await session.commit()

    cnt = await vec.add_chunks(record.id, chunks)  # type: ignore[arg-type]
    record.indexed = cnt > 0
    session.add(record)
    await session.commit()

    pre.update({"chunks": cnt})
    return cnt, ""


async def save_upload(session: AsyncSession, uploads_dir: Path, file, source: str) -> DocumentRecord:
    uploads_dir.mkdir(parents=True, exist_ok=True)
    safe_name = getattr(file, "filename", "document") or "document"
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported extension {ext or 'none'}")
    target = uploads_dir / f"{uuid4().hex}{ext}"
    with target.open("wb") as wf:
        shutil.copyfileobj(file.file, wf)
    cs = file_checksum(target)
    mime = getattr(file, "content_type", "") or ""
    rec = DocumentRecord(
        filename=safe_name,
        stored_path=str(target),
        mime=mime,
        source=source,
        checksum=cs,
    )
    session.add(rec)
    await session.commit()
    await session.refresh(rec)
    return rec


async def process_document_pipeline(
    session: AsyncSession,
    vec: VectorBackend,
    record: DocumentRecord,
) -> dict:
    log: dict[str, object] = {}
    can = await ensure_rag_config(session)
    if not can.ingestion_enabled:
        return {"ok": False, "detail": "ingestion disabled"}
    n, warn = await ingest_file_to_vector(session, vec, rag=can, record=record, preprocess_log=log)
    return {"ok": True, "chunks": n, "warning": warn, "preprocess": log}
