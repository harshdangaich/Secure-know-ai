from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.config import get_settings
from app.deps import get_db, require_admin
from app.models.db_models import DocumentChunk, DocumentRecord, User, UserRole
from app.schemas.admin import DocumentOut, RagConfigOut, RagConfigUpdate
from app.schemas.auth import ManagedUserCreate, UserOut
from app.scheduler_service import sync_folder_job
from app.services.ingestion_service import process_document_pipeline, save_upload
from app.services.password import hash_password
from app.services.rag_config_service import get_rag_config, patch_rag_config

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/rag-config", response_model=RagConfigOut)
async def read_rag_config(session: AsyncSession = Depends(get_db)):
    return await get_rag_config(session)


@router.patch("/rag-config", response_model=RagConfigOut)
async def update_rag_config(patch: RagConfigUpdate, session: AsyncSession = Depends(get_db)):
    data = patch.model_dump(exclude_unset=True)
    return await patch_rag_config(session, **data)


class SystemInfo(BaseModel):
    default_locale: str
    vector_backend: str


@router.get("/system-info", response_model=SystemInfo)
async def system_info():
    s = get_settings()
    return SystemInfo(default_locale=s.default_locale, vector_backend=s.vector_backend)


def vec_from_request(request: Request):
    holder = getattr(request.app.state, "vec_holder", None)
    if holder is None or holder.get("vec") is None:
        raise HTTPException(status_code=500, detail="Vector store unavailable")
    return holder["vec"]


@router.get("/documents", response_model=list[DocumentOut])
async def documents(session: AsyncSession = Depends(get_db)):
    result = await session.execute(select(DocumentRecord).order_by(DocumentRecord.created_at.desc()))  # type: ignore[arg-type]
    return list(result.scalars().all())[:500]


@router.post("/documents/upload", response_model=DocumentOut)
async def upload_document(
    request: Request,
    session: AsyncSession = Depends(get_db),
    file: UploadFile = File(...),
):
    cfg = await get_rag_config(session)
    if not cfg.ingestion_enabled:
        raise HTTPException(status_code=403, detail="Ingestion disabled")
    uploads = Path(get_settings().uploads_dir)
    try:
        rec = await save_upload(session, uploads, file, source="upload")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    summary = await process_document_pipeline(session, vec_from_request(request), rec)
    if not summary.get("ok"):
        raise HTTPException(status_code=400, detail=summary.get("detail") or summary)
    await session.refresh(rec)
    return rec


@router.delete("/documents/{document_id}")
async def delete_document(
    document_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db),
):
    rec = await session.get(DocumentRecord, document_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Not found")

    await vec_from_request(request).delete_document_chunks(document_id)

    res = await session.execute(select(DocumentChunk).where(DocumentChunk.document_id == document_id))
    for row in res.scalars():
        await session.delete(row)

    fp = Path(rec.stored_path)
    await session.delete(rec)
    await session.commit()

    try:
        if fp.exists():
            fp.unlink()
    except OSError:
        pass

    return {"ok": True}


@router.post("/documents/{document_id}/reindex", response_model=DocumentOut)
async def reindex_document(
    document_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db),
):
    rec = await session.get(DocumentRecord, document_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Missing document")
    cfg = await get_rag_config(session)
    if not cfg.ingestion_enabled:
        raise HTTPException(status_code=403, detail="Ingestion disabled")
    summary = await process_document_pipeline(session, vec_from_request(request), rec)
    if not summary.get("ok"):
        raise HTTPException(status_code=400, detail=summary.get("detail") or summary)
    await session.refresh(rec)
    return rec


@router.post("/sync/simulated-sharepoint")
async def simulated_sync(request: Request):
    settings = get_settings()
    await sync_folder_job(settings, vec_from_request(request))
    return {"status": "completed"}


@router.post("/users", response_model=UserOut, status_code=201)
async def create_managed_user(payload: ManagedUserCreate, session: AsyncSession = Depends(get_db)):
    res = await session.execute(select(User).where(User.username == payload.username))
    if res.scalars().first():
        raise HTTPException(status_code=400, detail="username taken")
    user = User(
        username=payload.username,
        hashed_password=hash_password(payload.password),
        role=payload.role,
        preferred_locale="",
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user
