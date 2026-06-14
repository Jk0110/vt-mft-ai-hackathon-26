"""SprintForge Scrum-Master tools exposed to the Project Assistant agent.

Each ``@tool`` wraps the deterministic ``sprint_analytics_service`` (read tools)
or the Azure DevOps REST write helpers (write tools). They return compact JSON
strings so the agent can narrate the result in the strict ticket format defined
by the system prompt. The agent must never compute counts/percentages itself —
it calls these tools and reports what they return.

Read tools default the project/team to the configured org defaults when the
caller omits them. Write tools are intentionally single-item and the system
prompt requires a user confirmation before they are invoked.
"""
from __future__ import annotations

import json
import logging

from agent_framework import tool

from app.agents.tools import ado_rest
from app.services import sprint_analytics_service as analytics

log = logging.getLogger(__name__)


def _ok(model) -> str:
    try:
        return model.model_dump_json()
    except AttributeError:
        return json.dumps(model)


def _err(exc: Exception) -> str:
    return json.dumps({"error": str(exc)})


# ---------------------------------------------------------------------------
# Read tools
# ---------------------------------------------------------------------------
@tool
def get_sprint_health(
    project: str | None = None,
    team: str | None = None,
    iteration_name: str | None = None,
) -> str:
    """Get deterministic sprint health: counts of open/in-progress/completed/blocked
    items, completion percentage, remaining hours, on-track verdict, plus at-risk
    and aging item lists. Defaults to the team's current sprint.

    Args:
        project: Azure DevOps project name. Omit to use the default project.
        team: Team name. Omit to use the default team.
        iteration_name: Sprint name (e.g. "Sprint 5"). Omit for the current sprint.
    """
    try:
        return _ok(analytics.get_sprint_health(project, team, iteration_name))
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


@tool
def get_team_workload(
    project: str | None = None,
    team: str | None = None,
    iteration_name: str | None = None,
) -> str:
    """Get per-person workload vs capacity for a sprint: item counts, remaining
    hours, capacity hours, utilisation %, and over/under-allocation status, plus
    the list of unassigned items. Use for "who is overloaded / who has capacity /
    which items are unassigned / what is my workload" questions.

    Args:
        project: Azure DevOps project name. Omit to use the default project.
        team: Team name. Omit to use the default team.
        iteration_name: Sprint name. Omit for the current sprint.
    """
    try:
        return _ok(analytics.get_team_workload(project, team, iteration_name))
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


@tool
def get_blockers(
    project: str | None = None,
    team: str | None = None,
    iteration_name: str | None = None,
) -> str:
    """Get blocked work items and unresolved dependencies for a sprint. Detects
    blocks via Blocked state, blocker/impediment tags, and unresolved
    predecessor/dependency links. Includes each blocker's owner.

    Args:
        project: Azure DevOps project name. Omit to use the default project.
        team: Team name. Omit to use the default team.
        iteration_name: Sprint name. Omit for the current sprint.
    """
    try:
        return _ok(analytics.get_blockers(project, team, iteration_name))
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


@tool
def get_work_item_details(work_item_id: int, project: str | None = None) -> str:
    """Get full detail for one work item: fields, description, owner, status,
    priority, sprint, comments, change history, parent/child hierarchy, related
    items and linked bugs. Use for "show/summarise/explain ticket X" questions.

    Args:
        work_item_id: The numeric Azure DevOps work item id.
        project: Azure DevOps project name. Omit to use the default project.
    """
    try:
        return _ok(analytics.get_work_item_detail(work_item_id, project))
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


@tool
def search_work_items(
    project: str | None = None,
    text: str | None = None,
    iteration_name: str | None = None,
    assignee: str | None = None,
    state: str | None = None,
    priority: int | None = None,
    work_item_type: str | None = None,
    area_path: str | None = None,
    tag: str | None = None,
    top: int = 50,
) -> str:
    """Search work items with optional filters (title text, sprint, assignee,
    state, priority, type, area path, tag). Returns matching tickets with link,
    owner, status, priority and sprint. Use for "search for login issues / show
    all critical bugs / tickets assigned to me" questions.

    Args:
        project: Azure DevOps project name. Omit to use the default project.
        text: Free text to match in the title.
        iteration_name: Restrict to a sprint/iteration path.
        assignee: Filter by assignee display name or email fragment.
        state: Exact state (e.g. "Active", "New", "Done").
        priority: Priority number 1 (highest) to 4 (lowest).
        work_item_type: e.g. "Bug", "User Story", "Task".
        area_path: Restrict to an area path.
        tag: Match a single tag.
        top: Max results (default 50).
    """
    try:
        return _ok(
            analytics.search_work_items(
                project,
                text,
                iteration_name=iteration_name,
                assignee=assignee,
                state=state,
                priority=priority,
                work_item_type=work_item_type,
                area_path=area_path,
                tag=tag,
                top=top,
            )
        )
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


@tool
def get_velocity(
    project: str | None = None, team: str | None = None, history_count: int = 5
) -> str:
    """Get team velocity: completed story points per recent sprint, the current
    sprint's points so far, the rolling average, and the trend (up/down/flat).

    Args:
        project: Azure DevOps project name. Omit to use the default project.
        team: Team name. Omit to use the default team.
        history_count: Number of past sprints to include (default 5).
    """
    try:
        return _ok(analytics.get_velocity(project, team, history_count))
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


@tool
def generate_sprint_report(
    kind: str = "sprint_health",
    project: str | None = None,
    team: str | None = None,
    iteration_name: str | None = None,
) -> str:
    """Generate a ready-to-share markdown report. Use for "generate sprint
    summary / blocker / workload / sprint health report" requests.

    Args:
        kind: One of "sprint_health", "blocker", or "workload".
        project: Azure DevOps project name. Omit to use the default project.
        team: Team name. Omit to use the default team.
        iteration_name: Sprint name. Omit for the current sprint.
    """
    try:
        return json.dumps(
            {"report": analytics.build_report(kind, project, team, iteration_name)}
        )
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


# ---------------------------------------------------------------------------
# Write tools (confirm-before-write — enforced by the system prompt)
# ---------------------------------------------------------------------------
@tool
def assign_work_item(work_item_id: int, assignee: str) -> str:
    """Assign (or reassign) a work item to a user. Confirm with the user first.

    Args:
        work_item_id: The numeric work item id.
        assignee: The new owner's display name or email/UPN.
    """
    try:
        ado_rest.update_work_item_fields(
            work_item_id, {"System.AssignedTo": assignee}
        )
        return json.dumps({"ok": True, "work_item_id": work_item_id, "assigned_to": assignee})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


@tool
def set_work_item_state(work_item_id: int, state: str) -> str:
    """Update a work item's state (e.g. "Active", "Resolved", "Done", "Blocked").
    Confirm with the user first.

    Args:
        work_item_id: The numeric work item id.
        state: The new state value.
    """
    try:
        ado_rest.update_work_item_fields(work_item_id, {"System.State": state})
        return json.dumps({"ok": True, "work_item_id": work_item_id, "state": state})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


@tool
def set_work_item_priority(work_item_id: int, priority: int) -> str:
    """Set a work item's priority (1 highest .. 4 lowest). Confirm first.

    Args:
        work_item_id: The numeric work item id.
        priority: Priority number 1-4.
    """
    try:
        ado_rest.update_work_item_fields(
            work_item_id, {"Microsoft.VSTS.Common.Priority": int(priority)}
        )
        return json.dumps({"ok": True, "work_item_id": work_item_id, "priority": int(priority)})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


@tool
def add_work_item_tags(work_item_id: int, tags: str, project: str | None = None) -> str:
    """Add one or more tags to a work item (existing tags are preserved). Confirm
    first. Tags are merged with the current tag set.

    Args:
        work_item_id: The numeric work item id.
        tags: Semicolon- or comma-separated tag(s) to add.
        project: Azure DevOps project name. Omit to use the default project.
    """
    try:
        detail = analytics.get_work_item_detail(work_item_id, project)
        new_tags = [t.strip() for t in tags.replace(",", ";").split(";") if t.strip()]
        merged = sorted({*detail.ticket.tags, *new_tags})
        ado_rest.update_work_item_fields(
            work_item_id, {"System.Tags": "; ".join(merged)}
        )
        return json.dumps({"ok": True, "work_item_id": work_item_id, "tags": merged})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


@tool
def add_work_item_comment(work_item_id: int, comment: str, project: str | None = None) -> str:
    """Add a discussion comment to a work item. This is non-destructive and may
    proceed without confirmation.

    Args:
        work_item_id: The numeric work item id.
        comment: The comment text.
        project: Azure DevOps project name. Omit to use the default project.
    """
    try:
        proj = analytics._resolve_project(project)
        ado_rest.add_work_item_comment(work_item_id, proj, comment)
        return json.dumps({"ok": True, "work_item_id": work_item_id})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


@tool
def move_work_item_to_iteration(
    work_item_id: int, iteration_path: str
) -> str:
    """Move a work item into a different sprint/iteration. Confirm first.

    Args:
        work_item_id: The numeric work item id.
        iteration_path: Full iteration path, e.g. "MyProject\\\\Sprint 6".
    """
    try:
        ado_rest.update_work_item_fields(
            work_item_id, {"System.IterationPath": iteration_path}
        )
        return json.dumps(
            {"ok": True, "work_item_id": work_item_id, "iteration_path": iteration_path}
        )
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


SPRINT_READ_TOOLS = [
    get_sprint_health,
    get_team_workload,
    get_blockers,
    get_work_item_details,
    search_work_items,
    get_velocity,
    generate_sprint_report,
]

SPRINT_WRITE_TOOLS = [
    assign_work_item,
    set_work_item_state,
    set_work_item_priority,
    add_work_item_tags,
    add_work_item_comment,
    move_work_item_to_iteration,
]

SPRINT_TOOLS = [*SPRINT_READ_TOOLS, *SPRINT_WRITE_TOOLS]
