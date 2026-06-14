"""Foundry IQ context provider.

Wraps the official ``AzureAISearchContextProvider`` from
``agent_framework_azure_ai_search`` so any Microsoft Agent Framework agent in
this app can pick up grounded Azure DevOps context on every turn — no manual
prompt manipulation. The Azure DevOps MCP server and REST tools remain
attached as the live execution path.
"""
from __future__ import annotations

import asyncio
import logging
from functools import lru_cache
from typing import Optional

from agent_framework_azure_ai_search import AzureAISearchContextProvider
from azure.core.credentials import AzureKeyCredential

from app.config import get_settings
from app.services.knowledge_service import _SEMANTIC_CONFIG_NAME, _embed

log = logging.getLogger(__name__)


_CONTEXT_PROMPT = (
    "Foundry IQ — grounded Azure DevOps context. "
    "Use the snippets below as the primary source when they answer the user's "
    "question; otherwise call the live Azure DevOps MCP / REST tools."
)


async def _async_embed_one(query: str) -> list[float]:
    """Async wrapper around the sync AOAI embedding call.

    Returns a zero-vector when the deployment is unavailable so the provider
    can fall back to keyword + semantic ranking instead of raising.
    """
    s = get_settings()
    try:
        vectors = await asyncio.to_thread(_embed, [query])
        if vectors and vectors[0]:
            return vectors[0]
    except Exception as exc:  # noqa: BLE001
        log.info("Foundry IQ embedding failed, using keyword/semantic only: %s", exc)
    return [0.0] * s.azure_search_embedding_dimensions


@lru_cache(maxsize=1)
def get_knowledge_provider() -> Optional[AzureAISearchContextProvider]:
    """Return a singleton ``AzureAISearchContextProvider`` or ``None``.

    Returns ``None`` when Azure AI Search is not configured — agents will then
    run with their tools only.
    """
    s = get_settings()
    if not (s.azure_search_endpoint and s.azure_search_key):
        log.info("Foundry IQ provider disabled: AZURE_SEARCH_* not configured")
        return None

    embedding_fn = _async_embed_one if s.azure_search_embedding_deployment else None

    return AzureAISearchContextProvider(
        endpoint=s.azure_search_endpoint,
        index_name=s.azure_search_index_name,
        api_key=AzureKeyCredential(s.azure_search_key),
        mode="semantic",
        top_k=6,
        semantic_configuration_name=_SEMANTIC_CONFIG_NAME,
        embedding_function=embedding_fn,
        context_prompt=_CONTEXT_PROMPT,
    )
