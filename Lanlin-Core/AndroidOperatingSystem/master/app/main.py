from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.batch_store import db_path
from app.db import init_db
from app.routers import batches, logs, sos


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        init_db(db_path())
        yield

    app = FastAPI(title="料子准备阶段控制台", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        # 本机 + 局域网（含自定义端口）可打开前端
        allow_origin_regex=(
            r"https?://("
            r"localhost|127\.0\.0\.1|"
            r"192\.168\.\d{1,3}\.\d{1,3}|"
            r"10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
            r"172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3}"
            r")(:\d+)?"
        ),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(batches.router, prefix="/api")
    app.include_router(logs.router, prefix="/api")
    app.include_router(sos.router, prefix="/api")

    @app.get("/api/health")
    def health():
        return {"ok": True}

    return app


app = create_app()
