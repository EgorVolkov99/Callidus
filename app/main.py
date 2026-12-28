from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.logger import logger
from app.core.database import SessionLocal
from app.api.routers.trash import purge_expired_trash
from app.api.routers import ssot
from app.api.dependencies import get_worker
from app.services.job_service import cleanup_jobs_on_lifecycle
from app.api.routers import (
    settings as settings_router,
    projects as projects_router,
    equipment as equipment_router,
    tasks as tasks_router,
    docs as docs_router,
    jobs as jobs_router,
    search as search_router,
    quality as quality_router,
    directories as directories_router,
    trash as trash_router,
)


class PollingAccessFilter(logging.Filter):
    """Скрывает из консоли частые GET-запросы поллинга очереди и дашборда."""
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        return "/api/jobs" not in msg and "/api/docs/status/" not in msg


logging.getLogger("uvicorn.access").addFilter(PollingAccessFilter())


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_directories()
    with SessionLocal() as db:
        purge_expired_trash(db)
        cleanup_jobs_on_lifecycle(db, phase="startup")

    worker = get_worker()
    worker.start()
    logger.info(f"=== {settings.APP_NAME} v{settings.APP_VERSION} запущен ===")
    try:
        yield
    finally:
        worker.stop()
        with SessionLocal() as db:
            cleanup_jobs_on_lifecycle(db, phase="shutdown")
        logger.info(f"=== {settings.APP_NAME} остановлен ===")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API-роутеры
app.include_router(settings_router.router, prefix="/api", tags=["Dashboard & Settings"])
app.include_router(projects_router.router, prefix="/api/projects", tags=["Projects"])
app.include_router(equipment_router.router, prefix="/api/equipment", tags=["Equipment"])
app.include_router(tasks_router.router, prefix="/api/tasks", tags=["Tasks & Matrix"])
app.include_router(jobs_router.router, prefix="/api/jobs", tags=["Generation Queue"])
app.include_router(search_router.router, prefix="/api/search", tags=["Global JSON Search"])
app.include_router(docs_router.router, prefix="/api", tags=["Documents"])
app.include_router(directories_router.router, prefix="/api/directories", tags=["Directories"])
app.include_router(trash_router.router, prefix="/api/trash", tags=["Trash"])
app.include_router(quality_router.router, prefix="/api", tags=["Quality, Remarks & ESKD"])
app.include_router(ssot.router, prefix="/api", tags=["ssot"])

# Раздача статических файлов фронтенда (JS/CSS/vendor)
if settings.FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(settings.FRONTEND_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_frontend():
    index_file = settings.FRONTEND_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": f"{settings.APP_NAME} API running. Open /docs for Swagger UI."}
