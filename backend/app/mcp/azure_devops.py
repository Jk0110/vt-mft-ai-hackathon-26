"""High-level Azure DevOps operations via the Azure DevOps MCP server.

Tool names match the @azure-devops/mcp TOOLSET (e.g., core_list_projects,
wit_create_work_item, repo_list_repos_by_project).
Work item creation uses JSON Patch-like format with fields as array of {name, value} objects.
Reference: https://github.com/microsoft/azure-devops-mcp/blob/main/docs/TOOLSET.md
"""
from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request
from typing import Any
import sys
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from app.config import get_settings
from app.core.auth import get_credential
from app.mcp.registry import azure_devops_mcp

log = logging.getLogger(__name__)
_ADO_SCOPE = "499b84ac-1321-427f-aa17-267ca6975798/.default"


def _ado_base_url() -> str:
    org = get_settings().ado_organization or ""
    if org.startswith("http"):
        return org.rstrip("/")
    return f"https://dev.azure.com/{org}"


def _enc(part: str) -> str:
    return urllib.parse.quote(part, safe="")


def _ado_rest_get(path: str) -> Any:
    token = get_credential().get_token(_ADO_SCOPE)
    url = f"{_ado_base_url()}/{path.lstrip('/')}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token.token}",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def _extract_text(content: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for block in content:
        if block.get("type") == "text":
            parts.append(block.get("text", ""))
    return "\n".join(parts)


def _extract_json(content: list[dict[str, Any]]) -> Any:
    text = _extract_text(content)
    if not text:
        return None

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    for marker in ("[", "{"):
        idx = text.find(marker)
        if idx != -1:
            try:
                return json.loads(text[idx:])
            except json.JSONDecodeError:
                pass

    log.warning("Failed to parse JSON response from MCP: text=%s...", text[:200])
    return text


# ---------------------------------------------------------------------------
# Internal helper — resolve repository name → GUID
# Many MCP tools require repositoryId as a GUID, not a plain name.
# ---------------------------------------------------------------------------
async def _get_repo_id(project: str, repository: str) -> str:
    """Return the GUID for a repository, falling back to the name on failure."""
    try:
        res = await azure_devops_mcp().call_tool(
            "repo_get_repo_by_name_or_id",
            {"project": project, "repositoryNameOrId": repository},
        )
        data = _extract_json(res)
        if isinstance(data, dict):
            repo_id = data.get("id")
            if repo_id:
                return str(repo_id)
    except Exception as exc:  # noqa: BLE001
        log.warning("Could not resolve repo ID for %s/%s: %s", project, repository, exc)
    return repository


# ---------------------------------------------------------------------------
# Core — projects / teams / identities
# ---------------------------------------------------------------------------
async def list_projects() -> Any:
    res = await azure_devops_mcp().call_tool("core_list_projects", {})
    return _extract_json(res)


async def list_project_teams(project: str) -> Any:
    """List all teams in a project."""
    res = await azure_devops_mcp().call_tool(
        "core_list_project_teams", {"project": project}
    )
    return _extract_json(res)


async def get_identity_ids(search_filter: str) -> Any:
    """Retrieve identity IDs by display name or UPN fragment."""
    res = await azure_devops_mcp().call_tool(
        "core_get_identity_ids", {"searchFilter": search_filter}
    )
    return _extract_json(res)


# ---------------------------------------------------------------------------
# Repos / branches / files
# ---------------------------------------------------------------------------
async def list_repos(project: str) -> Any:
    res = await azure_devops_mcp().call_tool(
        "repo_list_repos_by_project", {"project": project}
    )
    return _extract_json(res)


async def list_branches(project: str, repository: str) -> Any:
    repo_id = await _get_repo_id(project, repository)
    res = await azure_devops_mcp().call_tool(
        "repo_list_branches_by_repo", {"repositoryId": repo_id}
    )
    return _extract_json(res)


async def list_changed_files(
    project: str, repository: str, branch: str, base: str = "main"
) -> Any:
    """Return recent commits on ``branch``.

    @azure-devops/mcp has no branch-diff tool. We query commits on the branch
    so callers can extract changed file paths from the commit objects.
    """
    res = await azure_devops_mcp().call_tool(
        "repo_search_commits",
        {
            "project": project,
            "repository": repository,
            "version": branch,
            "versionType": "branch",
            "top": 50,
        },
    )
    return _extract_json(res)


async def get_file(project: str, repository: str, path: str, branch: str) -> str:
    repo_id = await _get_repo_id(project, repository)
    res = await azure_devops_mcp().call_tool(
        "repo_get_file_content",
        {
            "repositoryId": repo_id,
            "path": path,
            "project": project,
            "version": branch,
            "versionType": "branch",
        },
    )
    return _extract_text(res)


# ---------------------------------------------------------------------------
# Work — iterations / team capacity / team members
# ---------------------------------------------------------------------------
async def list_team_members(project: str, team: str) -> Any:
    """Return team members for a project team."""

    async def fallback_team_members() -> Any:
        try:
            data = _ado_rest_get(
                f"_apis/projects/{_enc(project)}/teams/{_enc(team)}/members?api-version=7.1"
            )
            if isinstance(data, dict):
                return data.get("value", [])
            if isinstance(data, list):
                return data
        except Exception as exc:  # noqa: BLE001
            log.warning("REST team members fallback failed (%s / %s): %s", project, team, exc)
        return []

    iterations: list[dict[str, Any]] = []

    try:
        iter_res = await azure_devops_mcp().call_tool(
            "work_list_team_iterations",
            {"project": project, "team": team},
        )
        raw = _extract_json(iter_res)

        if isinstance(raw, list):
            iterations = raw
        elif isinstance(raw, dict):
            iterations = raw.get("value", [])
    except Exception as exc:  # noqa: BLE001
        log.warning("list_team_iterations failed (%s / %s): %s", project, team, exc)

    if iterations:
        iteration_id = iterations[0].get("id") or iterations[0].get("path", "")
        try:
            cap_res = await azure_devops_mcp().call_tool(
                "work_get_team_capacity",
                {"project": project, "team": team, "iterationId": iteration_id},
            )
            raw_cap = _extract_json(cap_res)

            if isinstance(raw_cap, dict):
                members = raw_cap.get("teamMembers") or raw_cap.get("value") or []
                if members:
                    return members

            if isinstance(raw_cap, list) and raw_cap:
                return raw_cap
        except Exception as exc:  # noqa: BLE001
            log.error("get_team_capacity failed (%s / %s): %s", project, team, exc)

    # Important: always fall back to normal team members
    return await fallback_team_members()


async def resolve_iteration_path(project: str, iteration_name: str | None) -> str | None:
    if not project or not iteration_name:
        return None
    # System.IterationPath is rooted at the project name with a single
    # backslash separator, e.g. "Fabric-Nexus\Sprint 1".
    return f"{project}\\{iteration_name}"


async def list_iterations(project: str, team: str) -> Any:
    res = await azure_devops_mcp().call_tool(
        "work_list_team_iterations",
        {"project": project, "team": team},
    )
    return _extract_json(res)


async def get_team_capacity(project: str, team: str, iteration_id: str) -> Any:
    res = await azure_devops_mcp().call_tool(
        "work_get_team_capacity",
        {"project": project, "team": team, "iterationId": iteration_id},
    )
    print("✅Fetched team capacity from Azure DevOps\n", _extract_json(res))
    return _extract_json(res)


# ---------------------------------------------------------------------------
# Work items
# ---------------------------------------------------------------------------
# Cache of the work item type names each project actually supports. Process
# templates differ (Basic has Issue/Epic/Task; Agile has User Story/Bug/...),
# so we discover the real types once per project and normalize requested types
# against them before creating.
_WIT_TYPE_CACHE: dict[str, list[str]] = {}

# When a requested type isn't available in the project, fall back to the first
# candidate that *is* available. Ordered by closest semantic match.
_WIT_FALLBACKS: dict[str, tuple[str, ...]] = {
    "user story": ("User Story", "Product Backlog Item", "Issue", "Task"),
    "product backlog item": ("Product Backlog Item", "User Story", "Issue", "Task"),
    "bug": ("Bug", "Issue", "Task"),
    "feature": ("Feature", "Epic"),
    "epic": ("Epic", "Feature", "Issue"),
    "issue": ("Issue", "Task", "User Story"),
    "task": ("Task", "Issue"),
}


def list_work_item_types(project: str) -> list[str]:
    """Return the work item type names a project supports (cached per project).

    Uses the REST API directly because it's synchronous and cheap, and the
    result is stable for the life of the process.
    """
    if project in _WIT_TYPE_CACHE:
        return _WIT_TYPE_CACHE[project]
    types: list[str] = []
    try:
        data = _ado_rest_get(
            f"{_enc(project)}/_apis/wit/workitemtypes?api-version=7.1"
        )
        types = [
            t.get("name")
            for t in (data.get("value", []) if isinstance(data, dict) else [])
            if t.get("name")
        ]
    except Exception as exc:  # noqa: BLE001
        log.warning("Could not list work item types for %s: %s", project, exc)
    if types:
        _WIT_TYPE_CACHE[project] = types
    return types


def normalize_work_item_type(project: str, requested: str) -> str:
    """Map a requested work item type to one the project actually supports.

    Returns the requested type unchanged when it's valid (case-insensitively),
    otherwise the closest available fallback. If the project's types can't be
    determined, the requested type is returned as-is.
    """
    available = list_work_item_types(project)
    if not available:
        return requested
    lower_to_actual = {t.lower(): t for t in available}
    req_lower = (requested or "").strip().lower()
    if req_lower in lower_to_actual:
        return lower_to_actual[req_lower]
    for candidate in _WIT_FALLBACKS.get(req_lower, ()):
        if candidate.lower() in lower_to_actual:
            log.info(
                "Work item type '%s' not in project '%s'; using '%s' instead.",
                requested, project, candidate,
            )
            return lower_to_actual[candidate.lower()]
    # No mapping matched — fall back to a generic task-like type if present.
    for generic in ("Task", "Issue"):
        if generic.lower() in lower_to_actual:
            log.info(
                "Work item type '%s' not in project '%s'; defaulting to '%s'.",
                requested, project, generic,
            )
            return lower_to_actual[generic.lower()]
    return available[0]


async def create_work_item(
    project: str,
    work_item_type: str,
    title: str,
    *,
    description: str | None = None,
    assigned_to: str | None = None,
    iteration_path: str | None = None,
    area_path: str | None = None,
    effort_hours: float | None = None,
    parent_id: int | None = None,
    tags: list[str] | None = None,
) -> Any:
    # Map the requested type to one the project actually supports (process
    # templates differ — e.g. Basic has no "User Story"/"Bug").
    resolved_type = normalize_work_item_type(project, work_item_type)

    # wit_create_work_item expects fields as array of {name, value} objects
    # All field values must be strings
    fields: list[dict[str, Any]] = [{"name": "System.Title", "value": str(title)}]
    if description:
        fields.append({"name": "System.Description", "value": str(description)})
    if assigned_to:
        fields.append({"name": "System.AssignedTo", "value": str(assigned_to)})
    if iteration_path:
        fields.append({"name": "System.IterationPath", "value": str(iteration_path)})
    if area_path:
        fields.append({"name": "System.AreaPath", "value": str(area_path)})
    if effort_hours is not None:
        fields.append({"name": "Microsoft.VSTS.Scheduling.RemainingWork", "value": str(int(effort_hours))})
        fields.append({"name": "Microsoft.VSTS.Scheduling.OriginalEstimate", "value": str(int(effort_hours))})
    if tags:
        fields.append({"name": "System.Tags", "value": "; ".join(tags)})

    log.debug(
        "Calling MCP create_work_item: project=%s type=%s (requested=%s) title=%s fields_count=%s",
        project,
        resolved_type,
        work_item_type,
        title[:60],
        len(fields),
    )
    res = await azure_devops_mcp().call_tool(
        "wit_create_work_item",
        {"project": project, "workItemType": resolved_type, "fields": fields},
    )
    log.debug("MCP response: %s", res)
    created = _extract_json(res)

    # The MCP server swallows Azure DevOps rejections (e.g. invalid type) into a
    # generic "Work item was not created" message. When the create did not yield
    # a real work item id, retry authoritatively via REST so we either succeed or
    # raise the *real* Azure DevOps error (legible to the agent and the user).
    if not (isinstance(created, dict) and created.get("id")):
        log.warning(
            "MCP create_work_item returned no id (response=%r); retrying via REST.",
            created,
        )
        created = _rest_create_work_item(
            project, resolved_type, fields, original_response=created
        )

    # Link to parent in a separate call (the create tool doesn't support parentId directly)
    if parent_id is not None and isinstance(created, dict):
        child_id = created.get("id")
        if child_id:
            try:
                await azure_devops_mcp().call_tool(
                    "wit_work_items_link",
                    {
                        "project": project,
                        "updates": [
                            {
                                "sourceId": parent_id,
                                "targetId": child_id,
                                "rel": "System.LinkTypes.Hierarchy-Forward",
                            }
                        ],
                    },
                )
            except Exception as exc:  # noqa: BLE001
                log.warning("Parent link failed (child %s → parent %s): %s", child_id, parent_id, exc)

    return created


def _rest_create_work_item(
    project: str,
    work_item_type: str,
    fields: list[dict[str, Any]],
    *,
    original_response: Any = None,
) -> dict[str, Any]:
    """Create a work item via the REST API, raising the real ADO error on failure.

    ``fields`` is the same ``[{name, value}, ...]`` list used for the MCP call.
    """
    from app.agents.tools.ado_rest import _request as _ado_request, AdoApiError

    patch = [
        {"op": "add", "path": f"/fields/{f['name']}", "value": f["value"]}
        for f in fields
    ]
    path = (
        f"{_enc(project)}/_apis/wit/workitems/${_enc(work_item_type)}"
        "?api-version=7.1"
    )
    try:
        data, _ = _ado_request(
            "POST",
            path,
            body=patch,
            extra_headers={"Content-Type": "application/json-patch+json"},
        )
        return data if isinstance(data, dict) else {}
    except AdoApiError as exc:
        # Surface the precise reason (e.g. VS402323 invalid type) plus the valid
        # types so the caller/agent can correct itself.
        available = list_work_item_types(project)
        hint = f" Valid types in '{project}': {', '.join(available)}." if available else ""
        raise RuntimeError(
            f"Could not create '{work_item_type}' work item in '{project}': "
            f"{exc.message}.{hint}"
        ) from exc



async def query_work_items(project: str, wiql: str) -> Any:
    res = await azure_devops_mcp().call_tool(
        "wit_query_by_wiql",
        {"wiql": wiql, "project": project},
    )
    return _extract_json(res)


# ---------------------------------------------------------------------------
# Wiki
# ---------------------------------------------------------------------------
async def create_or_update_wiki_page(
    project: str,
    wiki_identifier: str,
    path: str,
    content: str,
) -> Any:
    res = await azure_devops_mcp().call_tool(
        "wiki_create_or_update_page",
        {
            "project": project,
            "wikiIdentifier": wiki_identifier,
            "path": path,
            "content": content,
        },
    )
    return _extract_json(res)


# ---------------------------------------------------------------------------
# Pipelines / builds (used by executive dashboard)
# ---------------------------------------------------------------------------
async def list_recent_builds(project: str, top: int = 25) -> Any:
    res = await azure_devops_mcp().call_tool(
        "pipelines_get_builds",
        {"project": project, "top": top},
    )
    return _extract_json(res)

if __name__ == "__main__":
    import asyncio

    async def main():
        # projects = []
        # project = await list_projects()
        # for proj in project:
        #     p = proj.get("name")
        #     print("Project:", p)
        #     projects.append(p)

        #     team = await list_project_teams(p)
        #     print(f"Teams in project {p}:\n{team.get("name")}")

        team_capacity = await get_team_capacity("Fabric-Nexus", "Fabric-Nexus Team", "7201f433-8295-45a4-86e9-e5a1ca74c593")
        print(f"Team capacity in Fabric-Nexus Team:\n{team_capacity}")

    asyncio.run(main())