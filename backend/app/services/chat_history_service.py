"""Persistence for Project Assistant conversations.

Conversations are stored as a single Cosmos document per (user, conversation)
in the shared ``EasyDevOps`` container, following the same single-table
pattern used by sprint plans. The document carries a ``user_id`` field which
is used to filter list / read / delete operations so one user never sees
another user's history.

Document shape::

    {
      "id": "chat::<user_id>::<conversation_id>",
      "type": "chat_conversation",
      "user_id": "<user_id>",
      "conversation_id": "<conversation_id>",
      "title": "Short summary from the first user message",
      "created_at": "<iso8601>",
      "updated_at": "<iso8601>",
      "messages": [
        {"role": "user"|"assistant", "content": "...", "ts": "<iso8601>"}
      ]
    }
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from app.core.cosmos import get_cosmos

log = logging.getLogger(__name__)

_DOC_TYPE = "chat_conversation"
_TITLE_MAX = 60


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _doc_id(user_id: str, conversation_id: str) -> str:
    return f"chat::{user_id}::{conversation_id}"


def _summarise_title(text: str) -> str:
    text = (text or "").strip().splitlines()[0] if text else "New conversation"
    return text[: _TITLE_MAX - 1] + "…" if len(text) > _TITLE_MAX else text


def new_conversation_id() -> str:
    return uuid.uuid4().hex[:12]


async def load_conversation(user_id: str, conversation_id: str) -> Dict[str, Any] | None:
    """Return the conversation document or ``None`` if it doesn't exist."""
    try:
        cosmos = get_cosmos()
        container = await cosmos.data()
        try:
            doc = await container.read_item(
                item=_doc_id(user_id, conversation_id),
                partition_key=_doc_id(user_id, conversation_id),
            )
        except Exception:
            # Fall back to a query (covers containers whose partition key
            # path isn't /id and avoids leaking 404 details).
            params = [
                {"name": "@id", "value": _doc_id(user_id, conversation_id)},
                {"name": "@uid", "value": user_id},
            ]
            async for item in cosmos.query(
                cosmos._settings.cosmos_container,
                "SELECT * FROM c WHERE c.id = @id AND c.user_id = @uid AND c.type = '"
                + _DOC_TYPE
                + "'",
                params,
            ):
                return item
            return None
        if doc.get("user_id") != user_id or doc.get("type") != _DOC_TYPE:
            return None
        return doc
    except Exception as exc:  # noqa: BLE001
        log.info("Cosmos load_conversation failed (continuing without history): %s", exc)
        return None


async def append_turn(
    user_id: str,
    conversation_id: str,
    user_message: str,
    assistant_reply: str,
) -> Dict[str, Any] | None:
    """Append one (user, assistant) pair to the conversation. Best-effort."""
    try:
        cosmos = get_cosmos()
        existing = await load_conversation(user_id, conversation_id) or {}
        now = _now_iso()
        messages: List[Dict[str, str]] = list(existing.get("messages", []))
        messages.append({"role": "user", "content": user_message, "ts": now})
        messages.append({"role": "assistant", "content": assistant_reply, "ts": now})

        doc: Dict[str, Any] = {
            "id": _doc_id(user_id, conversation_id),
            "type": _DOC_TYPE,
            "user_id": user_id,
            "conversation_id": conversation_id,
            "title": existing.get("title") or _summarise_title(user_message),
            "created_at": existing.get("created_at") or now,
            "updated_at": now,
            "messages": messages,
        }
        await cosmos.upsert(cosmos._settings.cosmos_container, doc)
        return doc
    except Exception as exc:  # noqa: BLE001
        log.info("Cosmos append_turn skipped (chat will still work, just not saved): %s", exc)
        return None


async def list_conversations(user_id: str) -> List[Dict[str, Any]]:
    """Return all conversations for a user, newest first. Returns metadata only."""
    try:
        cosmos = get_cosmos()
        params = [{"name": "@uid", "value": user_id}]
        rows: List[Dict[str, Any]] = []
        async for item in cosmos.query(
            cosmos._settings.cosmos_container,
            "SELECT c.id, c.conversation_id, c.title, c.created_at, c.updated_at, "
            "ARRAY_LENGTH(c.messages) AS message_count "
            "FROM c WHERE c.user_id = @uid AND c.type = '" + _DOC_TYPE + "' "
            "ORDER BY c.updated_at DESC",
            params,
        ):
            rows.append(item)
        return rows
    except Exception as exc:  # noqa: BLE001
        log.info("Cosmos list_conversations failed: %s", exc)
        return []


async def delete_conversation(user_id: str, conversation_id: str) -> bool:
    """Delete one of the user's conversations. Returns True on success."""
    try:
        cosmos = get_cosmos()
        container = await cosmos.data()
        # Read first so we can confirm ownership before deleting.
        doc = await load_conversation(user_id, conversation_id)
        if not doc:
            return False
        if doc.get("user_id") != user_id:
            return False
        try:
            await container.delete_item(
                item=_doc_id(user_id, conversation_id),
                partition_key=_doc_id(user_id, conversation_id),
            )
        except Exception:
            # Try the alternate partition-key path (rare).
            await container.delete_item(
                item=_doc_id(user_id, conversation_id),
                partition_key=user_id,
            )
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("Cosmos delete_conversation failed: %s", exc)
        return False
