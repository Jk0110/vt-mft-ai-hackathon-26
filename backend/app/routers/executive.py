from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.core.roles import require_role
from app.models.executive import (
    ExecChatRequest,
    ExecChatResponse,
    ExecutiveDashboard,
)
from app.services.executive_service import answer_question, build_dashboard

router = APIRouter(
    prefix="/api/executive",
    tags=["executive"],
    dependencies=[Depends(require_role("manager", "executive"))],
)


@router.get("/dashboard", response_model=ExecutiveDashboard)
async def dashboard(project: str) -> ExecutiveDashboard:
    try:
        return await build_dashboard(project)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/chat", response_model=ExecChatResponse)
async def chat(req: ExecChatRequest) -> ExecChatResponse:
    try:
        return await answer_question(req)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc
