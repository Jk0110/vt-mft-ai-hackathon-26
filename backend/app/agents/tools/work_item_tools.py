from __future__ import annotations

import json
from agent_framework import tool

from app.mcp.azure_devops import create_work_item


@tool
async def create_ado_work_item(
    project: str,
    work_item_type: str,
    title: str,
    description: str = "",
    assigned_to: str = "",
    iteration_path: str = "",
    area_path: str = "",
) -> str:
    """Create an Azure DevOps work item.

    Use this when the user explicitly asks to create a new Azure DevOps work item.
    Required:
    - project
    - work_item_type: the desired type. If the project's process doesn't support
      it (e.g. a Basic-process project has no "User Story"/"Bug"), the closest
      supported type is used automatically and reported back in the result.
    - title

    Optional:
    - description
    - assigned_to: assignee email address / UPN
    - iteration_path: full Azure DevOps iteration path, e.g. Project\\Sprint 1
    - area_path: full Azure DevOps area path
    """

    try:
        result = await create_work_item(
            project=project,
            work_item_type=work_item_type,
            title=title,
            description=description or None,
            assigned_to=assigned_to or None,
            iteration_path=iteration_path or None,
            area_path=area_path or project,
        )

        actual_type = (
            (result.get("fields", {}) or {}).get("System.WorkItemType")
            or work_item_type
        )
        return json.dumps(
            {
                "created": True,
                "id": result.get("id"),
                "url": (result.get("_links", {}) or {}).get("html", {}).get("href", ""),
                "title": title,
                "requested_type": work_item_type,
                "type": actual_type,
            },
            indent=2,
        )

    except Exception as exc:
        return json.dumps(
            {
                "created": False,
                "error": str(exc),
                "hint": "Check work item type, assignee email, area path, and iteration path.",
            },
            indent=2,
        )