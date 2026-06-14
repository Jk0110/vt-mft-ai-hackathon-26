"""Foundry integration using the official Microsoft Agent Framework pattern.

Creates a shared ``FoundryChatClient`` with ``AzureCliCredential`` exactly as
shown in the microsoft/agent-framework quickstart. Run ``az login`` first.
"""
from __future__ import annotations

import json
import logging
from functools import lru_cache
from typing import Any

from agent_framework import Agent
from agent_framework.foundry import FoundryChatClient
from azure.identity import AzureCliCredential

from app.config import get_settings

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_foundry_client() -> FoundryChatClient:
    """Return the shared FoundryChatClient instance backed by AzureCliCredential."""
    settings = get_settings()
    if not settings.foundry_project_endpoint:
        raise RuntimeError(
            "FOUNDRY_PROJECT_ENDPOINT is not configured. "
            "Set it in .env or the environment and run `az login`."
        )
    return FoundryChatClient(
        credential=AzureCliCredential(),
        project_endpoint=settings.foundry_project_endpoint,
        model=settings.foundry_model_deployment,
    )


def make_agent(instructions: str, *, tools: list | None = None) -> Agent:
    """Factory: create an Agent backed by the shared FoundryChatClient."""
    kwargs: dict[str, Any] = {
        "client": get_foundry_client(),
        "instructions": instructions,
    }
    if tools:
        kwargs["tools"] = tools
    return Agent(**kwargs)


# ---------------------------------------------------------------------------
# Backward-compat shim used by main.py lifespan
# ---------------------------------------------------------------------------

class _FoundryShim:
    """Thin shim so main.py lifespan can still call .close() without error."""

    async def close(self) -> None:  # noqa: D401
        """No-op: FoundryChatClient lifecycle is managed by agent-framework."""


@lru_cache(maxsize=1)
def get_foundry() -> _FoundryShim:
    return _FoundryShim()
