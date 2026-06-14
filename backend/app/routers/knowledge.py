"""Foundry IQ — knowledge index endpoints.

Exposes:
    POST /api/knowledge/refresh   — kick off a fresh indexer run
    GET  /api/knowledge/status    — last run summary + freshness for the UI
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from app.services import knowledge_service

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


@router.get("/status")
async def get_status() -> dict:
    """Return the freshness badge data — last refresh time, doc counts, in-progress flag."""
    return await knowledge_service.get_status()


@router.post("/refresh")
async def refresh() -> dict:
    """Start a refresh job (returns immediately; status reflects progress)."""
    try:
        return await knowledge_service.refresh_knowledge()
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("knowledge refresh failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
