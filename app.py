"""FastAPI application factory and static React dashboard host for SENTINEL AI."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api.routes import router as api_router
from config import BASE_DIR, SentinelConfig, ensure_directories
from core.pipeline import SurveillancePipeline
from utils.logger import get_logger, setup_logger

FRONTEND_DIST_DIR = BASE_DIR / "frontend" / "dist"


def create_app(config: SentinelConfig | None = None) -> FastAPI:
    ensure_directories()
    cfg = config or SentinelConfig.load()
    setup_logger(cfg.log_level, cfg.logs_dir)
    logger = get_logger("app")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        pipeline = SurveillancePipeline(config=cfg)
        app.state.pipeline = pipeline
        logger.info("SENTINEL AI backend initialized (device=%s)", pipeline.detector.device)
        try:
            yield
        finally:
            logger.info("Shutting down SENTINEL AI pipeline...")
            pipeline.shutdown()

    app = FastAPI(
        title="SENTINEL AI",
        description="Offline Intelligent CCTV Surveillance Backend",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)

    if FRONTEND_DIST_DIR.exists():
        assets_dir = FRONTEND_DIST_DIR / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API route not found")
            target = FRONTEND_DIST_DIR / full_path
            if full_path and target.exists() and target.is_file():
                return FileResponse(str(target))
            return FileResponse(str(FRONTEND_DIST_DIR / "index.html"))

    return app


app = create_app()
