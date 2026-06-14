"""SprintForge - capacity-aware sprint planning service."""
from __future__ import annotations

from http.client import HTTPException
import json
import logging
import re
import uuid
from datetime import date, timedelta
from typing import Any

from app.agents.base import AgentContext
from app.agents.sprintforge_agent import get_sprintforge_agent
from app.core.cosmos import get_cosmos
from app.mcp import azure_devops as ado
from app.models.sprint import (
    CalendarEvent,
    Developer,
    FailedWorkItem,
    IterationOption,
    PublishSprintRequest,
    PublishSprintResponse,
    PublishedWorkItem,
    SprintPlan,
    SprintPlanRequest,
    TeamRosterRequest,
    TeamRosterResponse,
    WorkItemDraft,
)

log = logging.getLogger(__name__)

# Full developer capacity assumption used whenever ADO has no capacity set
# for a sprint. 8h/day x 5 days = 40h/wk (= 80h for a 10-day sprint).
_DEFAULT_HOURS_PER_DAY = 8.0

_PLAN_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "sprint_plan",
        "schema": {
            "type": "object",
            "required": ["summary", "work_items"],
            "properties": {
                "summary": {"type": "string"},
                "work_items": {
                    "type": "array",
                    "minItems": 6,
                    "items": {
                        "type": "object",
                        "required": [
                            "temp_id",
                            "type",
                            "title",
                            "description",
                            "estimate_hours",
                            "priority",
                        ],
                        "properties": {
                            "temp_id": {"type": "string"},
                            "type": {
                                "enum": ["Epic", "Feature", "User Story", "Task", "Bug"]
                            },
                            "title": {"type": "string"},
                            "description": {"type": "string"},
                            "parent_temp_id": {"type": ["string", "null"]},
                            "assigned_to": {"type": ["string", "null"]},
                            "estimate_hours": {"type": "number"},
                            "priority": {"type": "integer", "minimum": 1, "maximum": 4},
                            "tags": {
                                "type": "array",
                                "items": {"type": "string"},
                                "default": [],
                            },
                        },
                    },
                },
            },
        },
    },
}


# ---------------------------------------------------------------------------
# Team roster lookup (used by the manager-confirmation step)
# ---------------------------------------------------------------------------

# async def fetch_iterations(project: str, team: str) -> list[IterationOption]:
#     """Return available team iterations for SprintForge selection."""
#     raw = await ado.list_iterations(project, team)
#     items: list[dict[str, Any]] = []
#     if isinstance(raw, list):
#         items = [i for i in raw if isinstance(i, dict)]
#     elif isinstance(raw, dict):
#         items = [i for i in (raw.get("value") or []) if isinstance(i, dict)]

#     out: list[IterationOption] = []
#     for i in items:
#         iid = str(i.get("id") or "")
#         path = str(i.get("path") or i.get("name") or "")
#         raw_name = i.get("name")
#         if raw_name:
#             name = str(raw_name)
#         else:
#             name = path.split("\\")[-1] if path else ""
#         if iid and path:
#             out.append(IterationOption(id=iid, name=name, path=path))
#     return out

async def _fetch_team_members(project: str, team: str) -> list[dict[str, Any]]:
    """Return raw ADO team member dicts (best-effort, never raises)."""
    members: list[dict[str, Any]] = []
    try:
        raw = await ado.list_team_members(project, team)
        if isinstance(raw, list):
            members = raw
        elif isinstance(raw, dict):
            members = raw.get("value", []) or raw.get("teamMembers", [])
    except Exception as exc:  # noqa: BLE001
        log.warning("ADO team members lookup failed: %s", exc)
    return members


def _to_developer(member: dict[str, Any], available_hours: float) -> Developer | None:
    """Convert an ADO member dict into a Developer model."""
    identity = member.get("identity", member)
    upn = (
        identity.get("uniqueName")
        or identity.get("mailAddress")
        or identity.get("id")
    )
    if not upn:
        return None
    return Developer(
        id=identity.get("id", upn),
        display_name=identity.get("displayName", upn),
        email=upn,
        skills=member.get("skills", []) or [],
        available_hours=available_hours,
    )


async def fetch_team_roster(req: TeamRosterRequest) -> TeamRosterResponse:
    """Return the team members with suggested capacities for manager confirmation."""
    try:
        print("👉 fetch_team_roster input:", req)
        members = await _fetch_team_members(req.project, req.team)
        suggested_hours = float(req.sprint_length_days) * _DEFAULT_HOURS_PER_DAY
        devs: list[Developer] = []
        for m in members:
            dev = _to_developer(m, suggested_hours)
            if dev:
                devs.append(dev)
        notes: list[str] = []
        if not devs:
            notes.append(
                "No team members or capacity were returned for this team. The plan "
                "will assume full capacity (8h/day) for any developers you add "
                "manually. You can still build a plan and assign work items by hand."
            )
        else:
            notes.append(
                f"Assuming full capacity of {suggested_hours:.0f}h per developer "
                f"({req.sprint_length_days} days x {_DEFAULT_HOURS_PER_DAY:.0f}h — "
                "40h/week). Adjust per person before generating the plan."
            )
        print("✅ Fetched team members and capacities : \n", devs, notes)
        return TeamRosterResponse(developers=devs, notes=notes)

    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc

# ---------------------------------------------------------------------------
# Plan generation
# ---------------------------------------------------------------------------

async def _resolve_developers(req: SprintPlanRequest) -> list[Developer]:
    """Use manager-confirmed roster if provided, otherwise fetch from ADO."""
    suggested = float(req.sprint_length_days) * _DEFAULT_HOURS_PER_DAY

    if req.developers:
        # If the manager passed a roster but some entries have no capacity,
        # default each missing one to the full-capacity assumption so the
        # agent can still load-balance against real numbers.
        normalised: list[Developer] = []
        for d in req.developers:
            hours = d.available_hours if d.available_hours and d.available_hours > 0 else suggested
            normalised.append(d.model_copy(update={"available_hours": hours}))
        return normalised

    members = await _fetch_team_members(req.project, req.team)
    if req.target_team_members:
        members = [
            m for m in members
            if (m.get("identity", m).get("uniqueName") or "") in req.target_team_members
        ]
    devs: list[Developer] = []
    for m in members:
        dev = _to_developer(m, suggested)
        if dev:
            devs.append(dev)
    return devs


def _capacity_block(devs: list[Developer]) -> str:
    if not devs:
        return (
            "(no developers confirmed - still produce the full breakdown with "
            "assigned_to: null so the manager can assign owners manually)"
        )
    lines = []
    for d in devs:
        skills = ", ".join(d.skills) if d.skills else "general"
        lines.append(
            f"- {d.display_name} <{d.email}> | {d.available_hours:.0f}h available | skills: {skills}"
        )
    return "\n".join(lines)


def _extract_plan_data(raw: str) -> dict[str, Any]:
    """Best-effort parse of the agent reply into ``{summary, work_items}``.

    The model is asked for raw JSON but sometimes wraps it in a ```json code
    fence or adds prose around it. We therefore try, in order:
      1. direct ``json.loads``
      2. the content of the first fenced code block
      3. the substring from the first ``{`` to the last ``}``
    Only if all of these fail do we fall back to an empty plan (so the UI shows
    an empty table rather than dumping raw JSON into the summary paragraph).
    """
    if not raw:
        return {"summary": "", "work_items": []}

    candidates: list[str] = [raw.strip()]

    # 2. fenced code block — ```json ... ``` or ``` ... ```
    fence = re.search(r"```(?:json)?\s*(.+?)```", raw, re.DOTALL | re.IGNORECASE)
    if fence:
        candidates.append(fence.group(1).strip())

    # 3. outermost { ... } object
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidates.append(raw[start : end + 1])

    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and "work_items" in data:
            return data

    log.warning(
        "SprintForge returned unparseable plan output (%d chars); using empty plan",
        len(raw),
    )
    return {
        "summary": "The planner could not produce a structured plan. Please try "
        "generating again.",
        "work_items": [],
    }


async def generate_plan(req: SprintPlanRequest) -> SprintPlan:
    developers = await _resolve_developers(req)
    total_capacity = sum(d.available_hours for d in developers)

    agent = get_sprintforge_agent()
    prompt = (
        "Build a COMPREHENSIVE sprint plan for the team below.\n\n"
        f"## Team ({len(developers)} developers, {total_capacity:.0f}h total capacity)\n"
        f"{_capacity_block(developers)}\n\n"
        f"## Sprint length\n{req.sprint_length_days} working days\n\n"
        f"## Feature / epic to deliver\n{req.feature_description}\n\n"
        "## Hard requirements\n"
        " - Produce ONE parent Feature (temp_id F-1) describing the deliverable.\n"
        " - Produce 3-7 User Stories (US-1, US-2, ...) under that Feature.\n"
        " - Produce 2-6 Tasks (T-1, T-2, ...) under EACH User Story (so 8-30 tasks total).\n"
        " - Sum of estimate_hours assigned to any single developer MUST NOT exceed\n"
        "   that developer's available_hours.\n"
        " - Spread tasks across the team so everyone is loaded 70-90% if possible.\n"
        " - Match tasks to skills where skills are provided.\n"
        " - If no developers are available, leave assigned_to as null but still\n"
        "   produce the full breakdown.\n"
        " - Use ONLY emails present in the team list for the assigned_to field.\n"
        " - Set priority 1 (critical) - 4 (low) on every item.\n"
        " - Set parent_temp_id correctly: stories point to F-1, tasks point to their story.\n"
    )

    ctx = AgentContext(persona="SprintForge", project=req.project)
    raw = await agent.chat(prompt, ctx, response_format=_PLAN_SCHEMA, temperature=0.2)
    data = _extract_plan_data(raw)

    work_items: list[WorkItemDraft] = []
    for w in data.get("work_items", []):
        try:
            work_items.append(WorkItemDraft(**w))
        except Exception as exc:  # noqa: BLE001 – skip malformed rows, keep the rest
            log.warning("Skipping malformed work item from planner: %s (%s)", exc, w)

    log.info(
        "SprintForge generated plan: %d work items, %d developers",
        len(work_items),
        len(developers),
    )

    plan = SprintPlan(
        plan_id=str(uuid.uuid4()),
        project=req.project,
        team=req.team,
        iteration_id=req.iteration_id,
        iteration_name=req.iteration_name,
        sprint_length_days=req.sprint_length_days,
        developers=developers,
        work_items=work_items,
        summary=data.get("summary", ""),
    )

    # Persist (best-effort)
    try:
        cosmos = get_cosmos()
        await cosmos.upsert(
            cosmos._settings.cosmos_container,
            {"id": plan.plan_id, "type": "sprint_plan", **plan.model_dump(mode="json")},
        )
    except Exception as exc:  # noqa: BLE001
        log.info("Cosmos persistence skipped (this is OK if Cosmos is not set up): %s", exc)

    return plan


async def save_plan_edits(plan: SprintPlan) -> SprintPlan:
    try:
        cosmos = get_cosmos()
        await cosmos.upsert(
            cosmos._settings.cosmos_container,
            {"id": plan.plan_id, "type": "sprint_plan", **plan.model_dump(mode="json")},
        )
    except Exception as exc:  # noqa: BLE001
        log.info("Cosmos persistence skipped: %s", exc)
    return plan


# ---------------------------------------------------------------------------
# Calendar layout
# ---------------------------------------------------------------------------

# A small palette of accessible colours assigned deterministically per
# developer (and a dim grey for Unassigned). Picked from the Fluent /
# Azure DevOps swatch.
_DEV_PALETTE = [
    "#0078d4",  # blue
    "#107c10",  # green
    "#5c2d91",  # purple
    "#d83b01",  # orange
    "#008272",  # teal
    "#b4009e",  # magenta
    "#797775",  # grey
    "#498205",  # olive
    "#c19c00",  # mustard
    "#a4262c",  # red
]
_UNASSIGNED_COLOR = "#a19f9d"


def _color_for(assignee: str | None, palette_index: dict[str, int]) -> str:
    if not assignee or assignee == "Unassigned":
        return _UNASSIGNED_COLOR
    if assignee not in palette_index:
        palette_index[assignee] = len(palette_index) % len(_DEV_PALETTE)
    return _DEV_PALETTE[palette_index[assignee]]


def to_calendar_events(plan: SprintPlan, start: date | None = None) -> list[CalendarEvent]:
    """Spread tasks across the sprint window per assignee using available hours.

    Each task becomes a single calendar event with start/end dates that
    represent the days the developer will spend on it.
    """
    start = start or date.today()
    events: list[CalendarEvent] = []
    per_dev_cursor: dict[str, date] = {}
    per_dev_hours_today: dict[str, float] = {}
    palette_index: dict[str, int] = {}
    hours_per_day = _DEFAULT_HOURS_PER_DAY

    # Map of temp_id -> title for parent display in calendar tooltips
    parent_title_by_id = {w.temp_id: w.title for w in plan.work_items}

    # Sort: critical priorities first, then by parent for grouping
    ordered = sorted(
        plan.work_items,
        key=lambda w: (w.priority, w.parent_temp_id or "", w.temp_id),
    )

    for item in ordered:
        if item.type not in ("Task", "Bug"):
            continue
        assignee = item.assigned_to or "Unassigned"
        cursor = per_dev_cursor.get(assignee, start)
        hours_left = float(item.estimate_hours or 0)
        seg_start = cursor

        # Skip weekends from the start
        while cursor.weekday() >= 5:
            cursor += timedelta(days=1)
            seg_start = cursor

        while hours_left > 0:
            key = f"{assignee}|{cursor.isoformat()}"
            already = per_dev_hours_today.get(key, 0.0)
            capacity = max(0.0, hours_per_day - already)
            if capacity == 0:
                cursor += timedelta(days=1)
                while cursor.weekday() >= 5:
                    cursor += timedelta(days=1)
                continue
            chunk = min(capacity, hours_left)
            per_dev_hours_today[key] = already + chunk
            hours_left -= chunk
            if hours_left == 0:
                end_date = cursor + timedelta(days=1)
                events.append(
                    CalendarEvent(
                        title=item.title,
                        start=seg_start,
                        end=end_date,
                        assignee=assignee,
                        work_item_temp_id=item.temp_id,
                        color=_color_for(assignee, palette_index),
                        estimate_hours=float(item.estimate_hours or 0),
                        work_item_type=item.type,
                        parent_title=parent_title_by_id.get(item.parent_temp_id or ""),
                    )
                )
            else:
                cursor += timedelta(days=1)
                while cursor.weekday() >= 5:
                    cursor += timedelta(days=1)
        per_dev_cursor[assignee] = cursor
    return events


# ---------------------------------------------------------------------------
# Publish to Azure DevOps
# ---------------------------------------------------------------------------

async def publish_plan(req: PublishSprintRequest) -> PublishSprintResponse:
    # print("👉 publish_plan called. Input:\n", req)
    plan = req.plan
    created: list[PublishedWorkItem] = []
    failed: list[FailedWorkItem] = []
    temp_to_real: dict[str, int] = {}
    iteration_path = await ado.resolve_iteration_path(
        project=plan.project,
        iteration_name=plan.iteration_name,
    )

    if not iteration_path:
        print(f"❌ Could not resolve Azure DevOps iteration path for project={plan.project} team={plan.team} iteration_name={plan.iteration_name}")
        raise RuntimeError(
            f"Could not resolve Azure DevOps sprint/iteration. "
            f"Project={plan.project}, Team={plan.team}, Iteration={plan.iteration_name or plan.iteration_id}. "
            "Please choose an existing Azure DevOps sprint before publishing."
        )

    log.info(
        "SprintForge publish: project=%s team=%s iteration_path=%s items=%d",
        plan.project,
        plan.team,
        iteration_path,
        len(plan.work_items),
    )

    # Create parents before children: Epic, Feature, User Story, then Tasks/Bugs.
    type_order = {"Epic": 0, "Feature": 1, "User Story": 2, "Task": 3, "Bug": 4}
    ordered = sorted(
        plan.work_items,
        key=lambda w: (type_order.get(w.type, 5), 0 if w.parent_temp_id is None else 1),
    )

    for item in ordered:
        parent_id = (
            temp_to_real.get(item.parent_temp_id) if item.parent_temp_id else None
        )
        result: Any = {}

        if req.create_in_azure_devops:
            try:
                result = await ado.create_work_item(
                    project=plan.project,
                    work_item_type=item.type,
                    title=item.title,
                    description=item.description,
                    assigned_to=item.assigned_to,
                    iteration_path=iteration_path,
                    effort_hours=item.estimate_hours,
                    parent_id=parent_id,
                    tags=item.tags,
                ) or {}
                log.debug(
                    "Created work item: %s (type=%s, parent=%s, assigned=%s)",
                    item.temp_id,
                    item.type,
                    parent_id,
                    item.assigned_to,
                )
            except Exception as exc:  # noqa: BLE001
                # Don't abort the whole publish — record this item as failed and
                # keep going so already-created items aren't reported as a total
                # failure. The response lists every failure for the manager.
                log.error(
                    "Failed to create work item '%s' (type=%s): %s",
                    item.title,
                    item.type,
                    exc,
                    exc_info=True,
                )
                failed.append(
                    FailedWorkItem(
                        temp_id=item.temp_id,
                        type=item.type,
                        title=item.title,
                        error=str(exc),
                    )
                )
                continue

        wid = int(result.get("id", 0)) if isinstance(result, dict) else 0
        url = (
            (result.get("_links", {}) or {}).get("html", {}).get("href", "")
            if isinstance(result, dict) else ""
        )
        temp_to_real[item.temp_id] = wid
        created.append(
            PublishedWorkItem(temp_id=item.temp_id, azure_devops_id=wid, url=url)
        )

    log.info(
        "SprintForge publish complete: created %d, failed %d (of %d work items)",
        len(created),
        len(failed),
        len(plan.work_items),
    )

    # Only treat it as a hard error when nothing at all could be created.
    if req.create_in_azure_devops and not created and failed:
        first = failed[0].error
        raise RuntimeError(f"Could not populate sprint data in Azure DevOps: {first}")

    return PublishSprintResponse(plan_id=plan.plan_id, created=created, failed=failed)
