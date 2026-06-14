"""DevLab — Wikify: document an Azure Repo branch and publish to the ADO wiki."""
from __future__ import annotations

import logging

from fastapi.concurrency import run_in_threadpool

from app.agents.base import AgentContext
from app.agents.devlab_agent import get_devlab_agent
from app.agents.prompts import DEVLAB_WIKIFY_PROMPT
from app.agents.tools import repo_provider
from app.models.developer import WikifyRequest, WikifyResponse

log = logging.getLogger(__name__)

_MAX_FILES = 40
_MAX_FILE_CHARS = 6000

# Source / config / doc files worth documenting. Binary and lock files skipped.
_DOC_EXTENSIONS = (
    ".py", ".ts", ".tsx", ".js", ".jsx", ".java", ".cs", ".go", ".rb", ".php",
    ".rs", ".cpp", ".c", ".h", ".sql", ".sh", ".ps1", ".yaml", ".yml", ".toml",
    ".json", ".md", ".html", ".css",
)


def _is_documentable(path: str) -> bool:
    return path.lower().endswith(_DOC_EXTENSIONS)


async def wikify_branch(req: WikifyRequest) -> WikifyResponse:
    """Generate org-grade docs for a repo branch and optionally publish to wiki."""
    # 1. Gather the branch's source files (the whole repo at that branch).
    all_paths = await run_in_threadpool(
        repo_provider.list_branch_files,
        req.provider,
        req.project,
        req.repository,
        req.branch,
    )
    paths = [p for p in all_paths if _is_documentable(p)][:_MAX_FILES]

    files_payload: list[dict[str, str]] = []
    for path in paths:
        try:
            content = await run_in_threadpool(
                repo_provider.get_file_content,
                req.provider,
                req.project,
                req.repository,
                path,
                req.branch,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("could not fetch %s: %s", path, exc)
            continue
        files_payload.append({"path": path, "excerpt": content[:_MAX_FILE_CHARS]})

    # 2. Ask the DevLab agent (Foundry) to write the documentation.
    agent = get_devlab_agent()
    ctx = AgentContext(persona="DevLab", project=req.project)
    prompt = (
        f"Generate organisation wiki documentation for repository "
        f"`{req.repository}` on branch `{req.branch}`. Explain the overall "
        "architecture, the main components, and how the code works end to end. "
        "Include a Mermaid `flowchart` and a Mermaid `sequenceDiagram`. "
        "Return Markdown only — no commentary outside the document.\n\n"
        f"Files:\n{files_payload}"
    )
    markdown = await agent.chat(
        prompt, ctx, temperature=0.3, system_override=DEVLAB_WIKIFY_PROMPT
    )

    # 3. Optionally publish the Markdown.
    published_url: str | None = None
    publish_error: str | None = None
    if req.publish_to_wiki:
        try:
            page_path = req.wiki_path or f"/{req.repository}/{req.branch}"
            result = await run_in_threadpool(
                repo_provider.publish_doc,
                req.provider,
                req.project,
                req.repository,
                page_path,
                markdown,
            )
            published_url = result.get("url")
        except Exception as exc:  # noqa: BLE001
            publish_error = str(exc)
            log.warning("wiki publish failed: %s", exc)

    return WikifyResponse(
        branch=req.branch,
        markdown=markdown,
        published_url=published_url,
        publish_error=publish_error,
    )
