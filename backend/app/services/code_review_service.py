"""DevLab — best practice adviser.

Pulls changed files from Azure DevOps, asks DevLab to review them against
language-specific best practices, and returns structured findings enriched
with Microsoft Learn citations.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from fastapi.concurrency import run_in_threadpool

from app.agents.devlab_agent import get_devlab_agent
from app.agents.base import AgentContext
from app.agents.tools import repo_provider
from app.mcp import microsoft_learn as learn
from app.models.developer import (
    BestPracticeFinding,
    Citation,
    ReviewRequest,
    ReviewResponse,
)

log = logging.getLogger(__name__)

_MAX_FILES = 25
_MAX_FILE_CHARS = 12000  # keep within model context

# Source-file extensions worth reviewing for best practices.
_CODE_EXTENSIONS = (
    ".py", ".ts", ".tsx", ".js", ".jsx", ".cs", ".java", ".go", ".rb",
    ".php", ".cpp", ".c", ".h", ".hpp", ".rs", ".kt", ".swift", ".scala",
    ".sql", ".sh", ".ps1", ".bicep", ".tf", ".yml", ".yaml", ".md",
)


_REVIEW_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "review",
        "schema": {
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "findings": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "required": ["file", "rule", "severity", "message"],
                        "properties": {
                            "file": {"type": "string"},
                            "line": {"type": ["integer", "null"]},
                            "rule": {"type": "string"},
                            "severity": {"enum": ["low", "medium", "high", "critical"]},
                            "message": {"type": "string"},
                            "suggestion": {"type": ["string", "null"]},
                            "doc_query": {"type": ["string", "null"]},
                        },
                    },
                },
            },
            "required": ["summary", "findings"],
        },
    },
}


def _detect_language(path: str) -> str:
    if path.endswith((".ts", ".tsx")):
        return "TypeScript"
    if path.endswith((".js", ".jsx")):
        return "JavaScript"
    if path.endswith(".py"):
        return "Python"
    if path.endswith(".cs"):
        return "C#"
    if path.endswith((".bicep", ".tf")):
        return "Infrastructure-as-code"
    if path.endswith(".yml") or path.endswith(".yaml"):
        return "YAML"
    if path.endswith(".md"):
        return "Markdown"
    return "Generic"


async def review_branch(req: ReviewRequest) -> ReviewResponse:
    agent = get_devlab_agent()

    all_paths = await run_in_threadpool(
        repo_provider.list_changed_files,
        req.provider,
        req.project,
        req.repository,
        req.branch,
        req.base_branch,
    )
    # Keep only reviewable source files, capped to protect the model context.
    paths = [p for p in all_paths if p.lower().endswith(_CODE_EXTENSIONS)][:_MAX_FILES]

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
        if not content:
            continue
        files_payload.append(
            {
                "path": path,
                "language": _detect_language(path),
                "content": content[:_MAX_FILE_CHARS],
            }
        )

    if not files_payload:
        return ReviewResponse(branch=req.branch, summary="No reviewable source files found.", findings=[])

    prompt = (
        f"Review the following files changed on branch `{req.branch}` "
        f"compared with `{req.base_branch}`. For each file, identify "
        "best-practice violations relevant to its language and frameworks. "
        "Return STRICT JSON only.\n\n"
        f"FILES = {json.dumps(files_payload)[:80000]}"
    )
    ctx = AgentContext(persona="DevLab", project=req.project)
    raw = await agent.chat(prompt, ctx, response_format=_REVIEW_SCHEMA)
    data: dict[str, Any] = json.loads(raw) if raw else {}

    findings: list[BestPracticeFinding] = []
    for item in data.get("findings", []):
        citations: list[Citation] = []
        doc_query = item.get("doc_query")
        if doc_query:
            try:
                search = await learn.search_docs(doc_query, top=3)
                citations = _citations_from_search(search)
            except Exception as exc:  # noqa: BLE001
                log.warning("learn search failed: %s", exc)
        findings.append(
            BestPracticeFinding(
                file=item["file"],
                line=item.get("line"),
                rule=item["rule"],
                severity=item["severity"],
                message=item["message"],
                suggestion=item.get("suggestion"),
                citations=citations,
            )
        )

    return ReviewResponse(
        branch=req.branch,
        summary=data.get("summary", ""),
        findings=findings,
    )


def _citations_from_search(search: Any) -> list[Citation]:
    citations: list[Citation] = []
    if isinstance(search, list):
        for block in search:
            if not isinstance(block, dict):
                continue
            text = block.get("text") or ""
            try:
                parsed = json.loads(text)
            except Exception:  # noqa: BLE001
                continue
            results = parsed.get("results") if isinstance(parsed, dict) else parsed
            if not isinstance(results, list):
                continue
            for r in results[:3]:
                title = r.get("title") or r.get("name") or "Microsoft Learn"
                url = r.get("url") or r.get("contentUrl")
                if url:
                    citations.append(Citation(title=title, url=url))
    return citations
