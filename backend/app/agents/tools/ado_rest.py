"""@tool functions that call the Azure DevOps REST API directly.

These complement the MCP server tools for cases where MCP either lacks a
tool or returns insufficient data (e.g. listing team members regardless
of sprint capacity configuration).

Authenticated with the same AzureCliCredential used everywhere else.
"""
from __future__ import annotations

import json
import logging
import time
import urllib.parse
import urllib.request
from typing import Any

from agent_framework import tool

from app.config import get_settings
from app.core.auth import get_credential

log = logging.getLogger(__name__)


def _base_url() -> str:
    org = get_settings().ado_organization or ""
    if org.startswith("http"):
        return org.rstrip("/")
    return f"https://dev.azure.com/{org}"


def _enc(part: str) -> str:
    return urllib.parse.quote(part, safe="")


class AdoApiError(Exception):
    """Azure DevOps REST error carrying the parsed message and HTTP status."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def _raise_ado_error(exc: urllib.error.HTTPError) -> "AdoApiError":
    """Convert an ADO HTTPError into an AdoApiError with the human message."""
    body = ""
    try:
        body = exc.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        pass
    message = f"HTTP {exc.code}"
    try:
        data = json.loads(body)
        if isinstance(data, dict) and data.get("message"):
            message = data["message"]
    except Exception:  # noqa: BLE001
        if body:
            message = body[:500]
    return AdoApiError(exc.code, message)


def _request(
    method: str,
    path: str,
    *,
    body: Any | None = None,
    extra_headers: dict[str, str] | None = None,
    retries: int = 4,
    backoff: float = 1.0,
) -> tuple[Any, dict[str, str]]:
    """Call an Azure DevOps REST resource and return ``(json, response_headers)``.

    Retries on transient connection drops (e.g. WinError 10054 / TCP reset) and
    HTTP 429 throttling, which Azure DevOps occasionally returns. Deterministic
    HTTP errors (4xx other than 429) are raised immediately so callers can react.
    """
    scope = get_settings().ado_scope
    url = f"{_base_url()}/{path.lstrip('/')}"
    payload = json.dumps(body).encode() if body is not None else None
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        token = get_credential().get_token(scope)
        headers = {
            "Authorization": f"Bearer {token.token}",
            "Accept": "application/json",
        }
        if payload is not None:
            headers["Content-Type"] = "application/json"
        if extra_headers:
            headers.update(extra_headers)
        req = urllib.request.Request(url, data=payload, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
                data = json.loads(raw) if raw else {}
                return data, dict(resp.headers)
        except urllib.error.HTTPError as exc:  # noqa: PERF203
            if exc.code != 429:
                raise _raise_ado_error(exc)
            last_exc = exc
            log.warning("ADO %s %s throttled (attempt %d/%d)", method, url, attempt, retries)
            if attempt < retries:
                time.sleep(backoff * attempt)
        except (urllib.error.URLError, OSError) as exc:
            # Covers transient TCP resets (WinError 10054 / ConnectionResetError),
            # socket timeouts and DNS hiccups — all retryable.
            last_exc = exc
            log.warning("ADO %s %s failed (attempt %d/%d): %s", method, url, attempt, retries, exc)
            if attempt < retries:
                time.sleep(backoff * attempt)
    raise last_exc if last_exc else RuntimeError(f"ADO {method} failed: {url}")


def _get(path: str, *, retries: int = 3, backoff: float = 1.0) -> Any:
    """GET an Azure DevOps REST resource as JSON."""
    data, _ = _request("GET", path, retries=retries, backoff=backoff)
    return data


@tool
def list_project_teams(project: str) -> str:
    """List all teams in an Azure DevOps project.

    Args:
        project: The Azure DevOps project name.
    """
    try:
        data = _get(f"_apis/projects/{_enc(project)}/teams?api-version=7.1")
        return json.dumps(data, indent=2)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": str(exc)})


@tool
def list_team_members(project: str, team: str) -> str:
    """Get all members of a specific team.

    Args:
        project: The Azure DevOps project name.
        team:    Team name or team GUID.
    """
    try:
        data = _get(f"_apis/projects/{_enc(project)}/teams/{_enc(team)}/members?api-version=7.1")
        return json.dumps(data, indent=2)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": str(exc)})


@tool
def get_project_info(project: str) -> str:
    """Get metadata about an Azure DevOps project (id, name, state).

    Args:
        project: Project name or GUID.
    """
    try:
        data = _get(f"_apis/projects/{_enc(project)}?api-version=7.1")
        return json.dumps(data, indent=2)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": str(exc)})


@tool
def list_projects() -> str:
    """List all Azure DevOps projects in the organisation."""
    try:
        data = _get("_apis/projects?api-version=7.1")
        return json.dumps(data, indent=2)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": str(exc)})


@tool
def get_work_item(work_item_id: int) -> str:
    """Fetch a single work item by id with all fields.

    Args:
        work_item_id: Numeric Azure DevOps work item id.
    """
    try:
        data = _get(f"_apis/wit/workItems/{int(work_item_id)}?$expand=all&api-version=7.1")
        return json.dumps(data, indent=2)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": str(exc)})


@tool
def list_repositories(project: str) -> str:
    """List all Git repositories in an Azure DevOps project.

    Args:
        project: The Azure DevOps project name or GUID.
    """
    try:
        repos = fetch_repositories(project)
        return json.dumps({"count": len(repos), "repositories": repos}, indent=2)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": str(exc)})


@tool
def list_repository_branches(project: str, repository: str) -> str:
    """List all branches in a specific Azure DevOps repository.

    Args:
        project:    The Azure DevOps project name or GUID.
        repository: Repository name or GUID.
    """
    try:
        branches = fetch_branches(project, repository)
        return json.dumps({"count": len(branches), "branches": branches}, indent=2)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"error": str(exc)})


# ---------------------------------------------------------------------------
# Plain helpers (no @tool wrapper) for reuse by routers/services.
# ---------------------------------------------------------------------------
def fetch_repositories(project: str) -> list[dict[str, Any]]:
    """Return Git repositories in a project via the Azure DevOps REST API."""
    data = _get(f"{_enc(project)}/_apis/git/repositories?api-version=7.1")
    return [
        {
            "id": r.get("id"),
            "name": r.get("name"),
            "defaultBranch": (r.get("defaultBranch") or "").replace("refs/heads/", ""),
            "webUrl": r.get("webUrl"),
        }
        for r in data.get("value", [])
    ]


def fetch_branches(project: str, repository: str) -> list[str]:
    """Return branch names in a repository via the Azure DevOps REST API."""
    data = _get(
        f"{_enc(project)}/_apis/git/repositories/{_enc(repository)}/refs"
        "?filter=heads/&api-version=7.1"
    )
    return [
        r.get("name", "").replace("refs/heads/", "")
        for r in data.get("value", [])
        if r.get("name")
    ]


def fetch_branch_files(project: str, repository: str, branch: str) -> list[str]:
    """Return all file (blob) paths on a branch via the Azure DevOps REST API."""
    data = _get(
        f"{_enc(project)}/_apis/git/repositories/{_enc(repository)}/items"
        "?scopePath=/&recursionLevel=Full"
        f"&versionDescriptor.version={_enc(branch)}&versionDescriptor.versionType=branch"
        "&api-version=7.1"
    )
    return [
        it.get("path")
        for it in data.get("value", [])
        if not it.get("isFolder") and it.get("path")
    ]


def fetch_changed_files(
    project: str, repository: str, branch: str, base: str = "main"
) -> list[str]:
    """Return file paths changed on ``branch`` relative to ``base``.

    Diffs the two branches via the Azure DevOps REST API. When ``branch`` equals
    ``base`` (or the diff is empty) it falls back to listing every file on the
    branch so a full best-practice review can still run.
    """
    if branch and base and branch != base:
        try:
            data = _get(
                f"{_enc(project)}/_apis/git/repositories/{_enc(repository)}/diffs/commits"
                f"?baseVersion={_enc(base)}&baseVersionType=branch"
                f"&targetVersion={_enc(branch)}&targetVersionType=branch"
                "&api-version=7.1"
            )
            paths = [
                c.get("item", {}).get("path")
                for c in data.get("changes", [])
                if isinstance(c, dict)
                and not c.get("item", {}).get("isFolder")
                and c.get("item", {}).get("path")
            ]
            if paths:
                return paths
        except Exception as exc:  # noqa: BLE001
            log.warning("diff %s..%s failed, falling back to full listing: %s", base, branch, exc)
    return fetch_branch_files(project, repository, branch)


def fetch_file_content(project: str, repository: str, path: str, branch: str) -> str:
    """Return the text content of a file on a branch via the Azure DevOps REST API."""
    data = _get(
        f"{_enc(project)}/_apis/git/repositories/{_enc(repository)}/items"
        f"?path={_enc(path)}&includeContent=true"
        f"&versionDescriptor.version={_enc(branch)}&versionDescriptor.versionType=branch"
        "&api-version=7.1"
    )
    if isinstance(data, dict):
        return data.get("content", "") or ""
    return ""


# ---------------------------------------------------------------------------
# Pull request helpers (REST API).
# ---------------------------------------------------------------------------
def fetch_pull_requests(project: str, repository: str) -> list[dict[str, Any]]:
    """Return active (open) pull requests for a repository."""
    data = _get(
        f"{_enc(project)}/_apis/git/repositories/{_enc(repository)}/pullrequests"
        "?searchCriteria.status=active&api-version=7.1"
    )
    prs: list[dict[str, Any]] = []
    for pr in data.get("value", []) if isinstance(data, dict) else []:
        pr_id = pr.get("pullRequestId")
        repo_url = (pr.get("repository") or {}).get("webUrl") or ""
        prs.append(
            {
                "id": pr_id,
                "title": pr.get("title") or "",
                "source_branch": (pr.get("sourceRefName") or "").replace("refs/heads/", ""),
                "target_branch": (pr.get("targetRefName") or "").replace("refs/heads/", ""),
                "author": (pr.get("createdBy") or {}).get("displayName") or "",
                "status": pr.get("status") or "active",
                "url": f"{repo_url}/pullrequest/{pr_id}" if repo_url and pr_id else "",
            }
        )
    return prs


def add_pull_request_comment(
    project: str, repository: str, pr_id: int, content: str
) -> dict[str, Any]:
    """Add a comment thread to a pull request. Returns ``{url, thread_id}``."""
    body = {
        "comments": [{"parentCommentId": 0, "content": content, "commentType": 1}],
        "status": 1,  # active
    }
    data, _ = _request(
        "POST",
        f"{_enc(project)}/_apis/git/repositories/{_enc(repository)}/pullRequests/"
        f"{pr_id}/threads?api-version=7.1",
        body=body,
    )
    thread_id = data.get("id") if isinstance(data, dict) else None
    return {"thread_id": thread_id, "url": ""}


# ---------------------------------------------------------------------------
# Azure DevOps Wiki helpers (REST API).
# ---------------------------------------------------------------------------
def fetch_wikis(project: str) -> list[dict[str, Any]]:
    """Return all wikis defined in a project."""
    data, _ = _request("GET", f"{_enc(project)}/_apis/wiki/wikis?api-version=7.1")
    return data.get("value", []) if isinstance(data, dict) else []


def ensure_wiki(project: str) -> str:
    """Return a usable wiki identifier, creating a project wiki if none exists."""
    wikis = fetch_wikis(project)
    if wikis:
        first = wikis[0]
        return str(first.get("name") or first.get("id"))

    proj = _get(f"_apis/projects/{_enc(project)}?api-version=7.1")
    project_id = proj.get("id") if isinstance(proj, dict) else None
    body = {
        "type": "projectWiki",
        "name": f"{project}.wiki",
        "projectId": project_id,
    }
    created, _ = _request(
        "POST", f"{_enc(project)}/_apis/wiki/wikis?api-version=7.1", body=body
    )
    return str(created.get("name") or created.get("id"))


def create_or_update_wiki_page(
    project: str, wiki_identifier: str, path: str, content: str
) -> dict[str, Any]:
    """Create a wiki page, or update it in place when it already exists.

    Azure DevOps requires the current ETag (``If-Match``) to update an existing
    page, so we probe for the page first and only send ``If-Match`` on update.
    The returned dict includes an ``action`` key ("created" | "updated").
    """
    page_url = (
        f"{_enc(project)}/_apis/wiki/wikis/{_enc(wiki_identifier)}/pages"
        f"?path={_enc(path)}&api-version=7.1"
    )

    etag: str | None = None
    try:
        _, headers = _request("GET", page_url)
        etag = headers.get("ETag") or headers.get("etag")
    except AdoApiError as exc:
        if exc.status != 404:
            raise  # 404 simply means the page does not exist yet

    extra = {"If-Match": etag} if etag else None
    data, _ = _request("PUT", page_url, body={"content": content}, extra_headers=extra)
    result = data if isinstance(data, dict) else {}
    result["action"] = "updated" if etag else "created"
    return result


# ---------------------------------------------------------------------------
# Work item analytics helpers (REST API) — the deterministic source of truth
# for sprint health, workload, blockers, search and reporting. The agent never
# computes these numbers itself; it calls the analytics service which builds on
# these helpers.
# ---------------------------------------------------------------------------
def work_item_url(project: str, work_item_id: int | str) -> str:
    """Return the browser URL for a work item (the canonical ADO ticket link)."""
    return f"{_base_url()}/{_enc(project)}/_workitems/edit/{work_item_id}"


def run_wiql(project: str, wiql: str) -> list[int]:
    """Run a WIQL query and return the matching work item ids (flat list).

    Works for both flat ``SELECT ... FROM WorkItems`` queries and tree/link
    queries (``FROM WorkItemLinks``) — in the latter case the target ids are
    returned.
    """
    data, _ = _request(
        "POST",
        f"{_enc(project)}/_apis/wit/wiql?api-version=7.1",
        body={"query": wiql},
    )
    if not isinstance(data, dict):
        return []
    ids: list[int] = []
    for row in data.get("workItems", []) or []:
        wid = row.get("id") if isinstance(row, dict) else None
        if wid is not None:
            ids.append(int(wid))
    for rel in data.get("workItemRelations", []) or []:
        target = rel.get("target") if isinstance(rel, dict) else None
        wid = target.get("id") if isinstance(target, dict) else None
        if wid is not None:
            ids.append(int(wid))
    # Preserve order, drop duplicates.
    seen: set[int] = set()
    out: list[int] = []
    for wid in ids:
        if wid not in seen:
            seen.add(wid)
            out.append(wid)
    return out


def get_work_items_batch(
    ids: list[int], fields: list[str] | None = None
) -> list[dict[str, Any]]:
    """Fetch many work items at once via the batch endpoint.

    The Azure DevOps batch endpoint accepts at most 200 ids per call, so larger
    lists are chunked. When ``fields`` is omitted the default relevant field set
    is requested. ``$expand=relations`` cannot be combined with ``fields`` so
    relations are fetched separately via :func:`get_work_item` when needed.
    """
    if not ids:
        return []
    default_fields = [
        "System.Id",
        "System.Title",
        "System.WorkItemType",
        "System.State",
        "System.AssignedTo",
        "System.IterationPath",
        "System.AreaPath",
        "System.Tags",
        "System.CreatedDate",
        "System.ChangedDate",
        "Microsoft.VSTS.Common.Priority",
        "Microsoft.VSTS.Scheduling.RemainingWork",
        "Microsoft.VSTS.Scheduling.OriginalEstimate",
        "Microsoft.VSTS.Scheduling.CompletedWork",
        "Microsoft.VSTS.Scheduling.StoryPoints",
    ]
    use_fields = fields or default_fields
    out: list[dict[str, Any]] = []
    for start in range(0, len(ids), 200):
        chunk = ids[start : start + 200]
        data, _ = _request(
            "POST",
            "_apis/wit/workitemsbatch?api-version=7.1",
            body={"ids": chunk, "fields": use_fields},
        )
        if isinstance(data, dict):
            out.extend(data.get("value", []) or [])
    return out


def get_work_item_with_relations(work_item_id: int) -> dict[str, Any]:
    """Fetch a single work item including parent/child/related link relations."""
    data = _get(
        f"_apis/wit/workItems/{int(work_item_id)}?$expand=relations&api-version=7.1"
    )
    return data if isinstance(data, dict) else {}


def get_work_items_relations_batch(ids: list[int]) -> list[dict[str, Any]]:
    """Fetch link relations for many work items in one call per 200-id chunk.

    The batch endpoint cannot combine ``fields`` with ``$expand``, so this is a
    separate call from :func:`get_work_items_batch`. Each returned item carries
    its ``relations`` array.
    """
    if not ids:
        return []
    out: list[dict[str, Any]] = []
    for start in range(0, len(ids), 200):
        chunk = ids[start : start + 200]
        data, _ = _request(
            "POST",
            "_apis/wit/workitemsbatch?api-version=7.1",
            body={"ids": chunk, "$expand": "relations"},
        )
        if isinstance(data, dict):
            out.extend(data.get("value", []) or [])
    return out


def get_work_item_updates(work_item_id: int) -> list[dict[str, Any]]:
    """Return the change history (revisions) for a work item."""
    data = _get(
        f"_apis/wit/workItems/{int(work_item_id)}/updates?api-version=7.1"
    )
    return data.get("value", []) if isinstance(data, dict) else []


def get_work_item_comments(work_item_id: int, project: str) -> list[dict[str, Any]]:
    """Return discussion comments for a work item (preview API)."""
    try:
        data = _get(
            f"{_enc(project)}/_apis/wit/workItems/{int(work_item_id)}/comments"
            "?api-version=7.1-preview.4"
        )
    except AdoApiError as exc:
        if exc.status == 404:
            return []
        raise
    return data.get("comments", []) if isinstance(data, dict) else []


def get_current_iteration(project: str, team: str) -> dict[str, Any] | None:
    """Return the team's current iteration (sprint), or ``None`` if not set."""
    try:
        data = _get(
            f"{_enc(project)}/{_enc(team)}/_apis/work/teamsettings/iterations"
            "?$timeframe=current&api-version=7.1"
        )
    except AdoApiError:
        return None
    values = data.get("value", []) if isinstance(data, dict) else []
    return values[0] if values else None


def list_team_iterations(project: str, team: str) -> list[dict[str, Any]]:
    """Return all iterations (sprints) configured for a team."""
    try:
        data = _get(
            f"{_enc(project)}/{_enc(team)}/_apis/work/teamsettings/iterations"
            "?api-version=7.1"
        )
    except AdoApiError:
        return []
    return data.get("value", []) if isinstance(data, dict) else []


def get_team_capacity(
    project: str, team: str, iteration_id: str
) -> list[dict[str, Any]]:
    """Return per-member capacity for an iteration (activity + hours/day)."""
    try:
        data = _get(
            f"{_enc(project)}/{_enc(team)}/_apis/work/teamsettings/iterations/"
            f"{_enc(iteration_id)}/capacities?api-version=7.1"
        )
    except AdoApiError:
        return []
    return data.get("value", []) if isinstance(data, dict) else []


def get_team_days_off(
    project: str, team: str, iteration_id: str
) -> list[dict[str, Any]]:
    """Return the team's collective days off for an iteration."""
    try:
        data = _get(
            f"{_enc(project)}/{_enc(team)}/_apis/work/teamsettings/iterations/"
            f"{_enc(iteration_id)}/teamdaysoff?api-version=7.1"
        )
    except AdoApiError:
        return []
    return data.get("daysOff", []) if isinstance(data, dict) else []


# ---------------------------------------------------------------------------
# Work item write helpers (REST API) — used by the confirm-before-write tools.
# ---------------------------------------------------------------------------
def update_work_item_fields(
    work_item_id: int, fields: dict[str, Any]
) -> dict[str, Any]:
    """Patch one or more fields on a work item via JSON-Patch.

    ``fields`` maps ADO reference names (e.g. ``System.State``) to their new
    values. Returns the updated work item.
    """
    patch = [
        {"op": "add", "path": f"/fields/{name}", "value": value}
        for name, value in fields.items()
    ]
    data, _ = _request(
        "PATCH",
        f"_apis/wit/workItems/{int(work_item_id)}?api-version=7.1",
        body=patch,
        extra_headers={"Content-Type": "application/json-patch+json"},
    )
    return data if isinstance(data, dict) else {}


def add_work_item_comment(
    work_item_id: int, project: str, text: str
) -> dict[str, Any]:
    """Add a discussion comment to a work item."""
    data, _ = _request(
        "POST",
        f"{_enc(project)}/_apis/wit/workItems/{int(work_item_id)}/comments"
        "?api-version=7.1-preview.4",
        body={"text": text},
    )
    return data if isinstance(data, dict) else {}


ADO_REST_TOOLS = [
    list_projects,
    list_project_teams,
    list_team_members,
    get_project_info,
    get_work_item,
]

# Repository / branch discovery tools used by the DevLab agent.
ADO_REPO_TOOLS = [
    list_repositories,
    list_repository_branches,
]
