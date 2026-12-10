from __future__ import annotations

from pathlib import Path
from threading import Lock
from typing import Any, Callable

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from feishu import FeishuClient

from .config import DashboardSettings
from .db import Database
from .migrations import apply_migrations
from .repositories import SessionRepository, SnapshotRepository
from .routes.auth import router as auth_router
from .routes.dashboard import router as dashboard_router
from .routes.sync import router as sync_router
from .routes.system import router as system_router
from .sync import SyncService


BASE = Path(__file__).parent


def create_app(
    settings: DashboardSettings | str | Path = DashboardSettings(),
    snapshot: dict[str, Any] | None = None,
    *,
    client_factory: Callable[..., FeishuClient] = FeishuClient,
) -> FastAPI:
    if not isinstance(settings, DashboardSettings):
        settings = DashboardSettings.from_env(settings)
    database = Database(settings.db_path)
    apply_migrations(database)

    app = FastAPI(title="Android 账号生产看板", version="1.0.0")
    templates = Jinja2Templates(directory=str(BASE / "templates"))
    app.mount(
        "/static",
        StaticFiles(directory=str(BASE / "templates" / "static")),
        name="static",
    )
    app.state.settings = settings
    app.state.database = database
    app.state.templates = templates
    app.state.client_factory = client_factory

    snapshots = SnapshotRepository(database)
    app.state.snapshots = snapshots
    app.state.projection_cache_lock = Lock()
    app.state.projection_cache_id = object()
    app.state.projection_cache_value = None
    app.state.migration_preview_cache_id = object()
    app.state.migration_preview_cache_value = None
    sync_service = SyncService(
        database,
        client_factory=client_factory,
        source=settings.feishu_source,
    )
    sync_service.interrupt_running()
    app.state.sync_service = sync_service
    if snapshot is not None:
        snapshots.import_local(snapshot, actor_id=None, partial=True)

    @app.middleware("http")
    async def load_user(request: Request, call_next):
        request.state.user = SessionRepository(database).resolve(
            request.cookies.get("dashboard_session", "")
        )
        return await call_next(request)

    app.include_router(auth_router)
    app.include_router(sync_router)
    app.include_router(dashboard_router)
    app.include_router(system_router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": "1.0.0"}

    return app
