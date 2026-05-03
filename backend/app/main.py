from contextlib import asynccontextmanager
from pathlib import Path

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.models.db_models  # noqa: F401  — register SQLModel metadata
from app.config import get_settings
from app.database import init_db
from app.routers import admin_router, auth_router, chat_router, health
from app.scheduler_service import schedule_sync
from app.services.vector_store import create_vector_backend


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    Path("data").mkdir(exist_ok=True)
    Path(settings.uploads_dir).mkdir(parents=True, exist_ok=True)
    Path(settings.sync_source_dir).mkdir(parents=True, exist_ok=True)

    await init_db()

    vec_holder: dict[str, object] = {"vec": None}
    try:
        if settings.use_real_vectors():
            vec_holder["vec"] = create_vector_backend(settings)
    except Exception:
        vec_holder["vec"] = None

    scheduler = AsyncIOScheduler()
    schedule_sync(scheduler, settings, vec_holder)
    scheduler.start()

    app.state.vec_holder = vec_holder
    app.state.scheduler = scheduler

    yield

    scheduler.shutdown(wait=False)


def build_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_list(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/")
    async def root():
        return {"service": settings.app_name, "docs": "/docs"}

    app.include_router(health.router)
    app.include_router(auth_router.router)
    app.include_router(chat_router.router)
    app.include_router(admin_router.router)
    return app


app = build_app()
