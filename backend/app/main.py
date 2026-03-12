"""
Curiosity Engine - FastAPI Application Entry Point
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.api.routes import chat, topics, progress, graph
from app.api.dependencies import close_llm

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-25s | %(levelname)-7s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle."""
    logger.info("🚀 Curiosity Engine starting up...")
    yield
    logger.info("🔌 Shutting down — closing connections...")
    await close_llm()
    logger.info("✅ Shutdown complete.")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title=settings.app_name,
        description="An adaptive learning platform that builds knowledge graphs and teaches through intelligent conversation.",
        version="1.0.0",
        lifespan=lifespan,
    )

    # CORS - allow React dev server
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register route modules
    app.include_router(chat.router, prefix="/api/chat", tags=["Chat"])
    app.include_router(topics.router, prefix="/api/topics", tags=["Topics"])
    app.include_router(progress.router, prefix="/api/progress", tags=["Progress"])
    app.include_router(graph.router, prefix="/api/graph", tags=["Graph"])

    @app.get("/api/health")
    async def health_check():
        return {"status": "ok", "app": settings.app_name}

    return app


app = create_app()
