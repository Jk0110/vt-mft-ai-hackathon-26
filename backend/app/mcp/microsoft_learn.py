"""Microsoft Learn MCP — used by DevLab to cite official best-practice docs."""
from __future__ import annotations

from typing import Any

from app.mcp.registry import microsoft_learn_mcp


async def search_docs(query: str, top: int = 5) -> Any:
    """Search Microsoft Learn for guidance relevant to ``query``."""
    return await microsoft_learn_mcp().call_tool(
        "microsoft_docs_search", {"query": query, "top": top}
    )


async def fetch_doc(url: str) -> Any:
    return await microsoft_learn_mcp().call_tool("microsoft_docs_fetch", {"url": url})
