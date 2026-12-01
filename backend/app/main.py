"""FastAPI application entry point for Threadly."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.export import router as export_router
from app.api.images import router as images_router
from app.api.linkedin import router as linkedin_router
from app.api.messages import router as messages_router
from app.api.posts import router as posts_router
from app.api.search import router as search_router
from app.api.settings import router as settings_router
from app.api.threads import router as threads_router
from app.config import get_settings
from app.db import ensure_fts_table
from app.graph.builder import open_compiled_graph


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize directories, FTS5 table, and the LangGraph SQLite checkpointer."""
    settings = get_settings()
    _ = settings.resolved_database_url
    checkpoint_path: Path = getattr(
        app.state, "checkpoint_db_override", None
    ) or settings.resolved_checkpoint_db
    _ = settings.resolved_upload_dir
    ensure_fts_table()

    async with open_compiled_graph(checkpoint_path) as compiled_graph:
        app.state.graph = compiled_graph
        yield


def create_app(checkpoint_db_override: Path | None = None) -> FastAPI:
    """Construct and configure the Threadly FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="Threadly API",
        version="0.1.0",
        description="Thread-isolated LinkedIn writing assistant backend.",
        lifespan=lifespan,
    )
    if checkpoint_db_override is not None:
        app.state.checkpoint_db_override = checkpoint_db_override

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.FRONTEND_ORIGIN],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health", tags=["health"])
    def health_check() -> dict[str, str]:
        """Basic health check endpoint."""
        return {"status": "ok"}

    app.include_router(threads_router, prefix="/api")
    app.include_router(messages_router, prefix="/api")
    app.include_router(posts_router, prefix="/api")
    app.include_router(images_router, prefix="/api")
    app.include_router(linkedin_router, prefix="/api")
    app.include_router(search_router, prefix="/api")
    app.include_router(export_router, prefix="/api")
    app.include_router(settings_router, prefix="/api")
    return app


app = create_app()
