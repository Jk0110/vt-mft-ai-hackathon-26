"""FastAPI entry point."""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.core.cosmos import get_cosmos
from app.core.logging import configure_logging
from app.routers import assistant, developer, executive, health, knowledge, sprint


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    yield
    # graceful close — FoundryChatClient lifecycle is managed by agent-framework
    await get_cosmos().close()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Easy DevOps AI API",
        description="Azure DevOps + Agile Planning agentic platform",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(developer.router)
    app.include_router(sprint.router)
    app.include_router(executive.router)
    app.include_router(assistant.router)
    app.include_router(knowledge.router)
    return app


app = create_app()
