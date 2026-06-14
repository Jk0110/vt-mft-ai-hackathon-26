"""Provider dispatcher: route repo/branch/file/publish calls to Azure or GitHub.

For both providers the ``owner`` argument carries the namespace:
- Azure DevOps: the *project* name.
- GitHub: the repository *owner* (user or org).

All functions are synchronous (urllib) and meant to be called via
``run_in_threadpool`` from async services/routers.
"""
from __future__ import annotations

from typing import Any, Literal

from app.agents.tools import ado_rest, github_rest

Provider = Literal["azure", "github"]

AZURE = "azure"
GITHUB = "github"


def _normalize(provider: str | None) -> str:
    return GITHUB if (provider or "").lower() == GITHUB else AZURE


def list_repositories(provider: str, owner: str) -> list[dict[str, Any]]:
    if _normalize(provider) == GITHUB:
        return github_rest.fetch_repositories(owner)
    return ado_rest.fetch_repositories(owner)


def list_branches(provider: str, owner: str, repository: str) -> list[str]:
    if _normalize(provider) == GITHUB:
        return github_rest.fetch_branches(owner, repository)
    return ado_rest.fetch_branches(owner, repository)


def list_changed_files(
    provider: str, owner: str, repository: str, branch: str, base: str = "main"
) -> list[str]:
    if _normalize(provider) == GITHUB:
        return github_rest.fetch_changed_files(owner, repository, branch, base)
    return ado_rest.fetch_changed_files(owner, repository, branch, base)


def list_branch_files(provider: str, owner: str, repository: str, branch: str) -> list[str]:
    if _normalize(provider) == GITHUB:
        return github_rest.fetch_branch_files(owner, repository, branch)
    return ado_rest.fetch_branch_files(owner, repository, branch)


def get_file_content(
    provider: str, owner: str, repository: str, path: str, branch: str
) -> str:
    if _normalize(provider) == GITHUB:
        return github_rest.fetch_file_content(owner, repository, path, branch)
    return ado_rest.fetch_file_content(owner, repository, path, branch)


def list_pull_requests(provider: str, owner: str, repository: str) -> list[dict[str, Any]]:
    if _normalize(provider) == GITHUB:
        return github_rest.fetch_pull_requests(owner, repository)
    return ado_rest.fetch_pull_requests(owner, repository)


def add_pr_comment(
    provider: str, owner: str, repository: str, pr_id: int, content: str
) -> dict[str, Any]:
    if _normalize(provider) == GITHUB:
        return github_rest.add_pull_request_comment(owner, repository, pr_id, content)
    return ado_rest.add_pull_request_comment(owner, repository, pr_id, content)



def publish_doc(
    provider: str,
    owner: str,
    repository: str | None,
    page_path: str,
    markdown: str,
    *,
    wiki_identifier: str | None = None,
    branch: str | None = None,
) -> dict[str, Any]:
    """Publish generated Markdown.

    - Azure: create/update a project wiki page (auto-creating the wiki).
    - GitHub: create/update a page in the repository's Wiki tab (git push to
      ``{repo}.wiki.git``).

    Returns a dict with ``action`` ("created" | "updated"), ``url``,
    ``page_path`` and ``wiki_identifier``.
    """
    if _normalize(provider) == GITHUB:
        if not repository:
            from app.agents.tools.ado_rest import AdoApiError

            raise AdoApiError(400, "GitHub publishing requires a repository.")
        result = github_rest.publish_wiki(owner, repository, page_path, markdown)
        return {
            "action": result.get("action", "updated"),
            "url": result.get("url"),
            "page_path": result.get("page_path", page_path),
            "wiki_identifier": repository,
        }

    wiki_id = wiki_identifier or ado_rest.ensure_wiki(owner)
    path = page_path if page_path.startswith("/") else f"/{page_path}"
    result = ado_rest.create_or_update_wiki_page(owner, wiki_id, path, markdown)
    return {
        "action": result.get("action", "updated"),
        "url": result.get("remoteUrl") or result.get("url"),
        "page_path": path,
        "wiki_identifier": wiki_id,
    }
