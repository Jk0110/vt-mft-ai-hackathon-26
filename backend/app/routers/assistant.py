"""Project Assistant chat endpoint with per-user persistent history."""
from __future__ import annotations

import logging
from typing import List, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

import uuid
from app.agents.assistant_agent import get_project_assistant_runtime
from app.services import chat_history_service as history



log = logging.getLogger(__name__)

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


def _require_user(x_user_id: Optional[str]) -> str:
    uid = (x_user_id or "").strip()
    if not uid:
        raise HTTPException(
            status_code=400,
            detail="Missing X-User-Id header. The Project Assistant requires a user "
            "identifier so each manager's chat history stays separate.",
        )
    return uid


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: Optional[str] = Field(
        default=None,
        description="Existing conversation to continue. Omit to start a new chat.",
    )


class ChatResponse(BaseModel):
    conversation_id: str
    reply: str


class ChatMessage(BaseModel):
    role: str
    content: str
    ts: Optional[str] = None


class ConversationSummary(BaseModel):
    conversation_id: str
    title: str
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    message_count: int = 0


class Conversation(BaseModel):
    conversation_id: str
    title: str
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    messages: List[ChatMessage] = Field(default_factory=list)


@router.post("/chat", response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
) -> ChatResponse:
    user_id = _require_user(x_user_id)

    conv_id = req.conversation_id or uuid.uuid4().hex[:12]
    runtime = get_project_assistant_runtime()

    try:
        reply = await runtime.run(conv_id, req.message)
    except Exception as exc:
        log.exception("assistant chat failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    # Best-effort: persist the turn so it shows up in /conversations.
    await history.append_turn(user_id, conv_id, req.message, reply)

    return ChatResponse(conversation_id=conv_id, reply=reply)


@router.get("/conversations", response_model=List[ConversationSummary])
async def list_user_conversations(
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
) -> List[ConversationSummary]:
    user_id = _require_user(x_user_id)
    rows = await history.list_conversations(user_id)
    return [
        ConversationSummary(
            conversation_id=row.get("conversation_id", ""),
            title=row.get("title", "") or "Untitled",
            created_at=row.get("created_at"),
            updated_at=row.get("updated_at"),
            message_count=int(row.get("message_count") or 0),
        )
        for row in rows
        if row.get("conversation_id")
    ]


@router.get("/conversations/{conversation_id}", response_model=Conversation)
async def get_user_conversation(
    conversation_id: str,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
) -> Conversation:
    user_id = _require_user(x_user_id)
    doc = await history.load_conversation(user_id, conversation_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return Conversation(
        conversation_id=doc.get("conversation_id", conversation_id),
        title=doc.get("title", "") or "Untitled",
        created_at=doc.get("created_at"),
        updated_at=doc.get("updated_at"),
        messages=[ChatMessage(**m) for m in doc.get("messages", []) if isinstance(m, dict)],
    )


@router.delete("/conversations/{conversation_id}")
async def delete(
    conversation_id: str,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
) -> dict:
    user_id = _require_user(x_user_id)
    # Drop the in-memory agent session and the persisted Cosmos document.
    get_project_assistant_runtime().reset(conversation_id)
    deleted = await history.delete_conversation(user_id, conversation_id)
    return {"conversation_id": conversation_id, "deleted": deleted}