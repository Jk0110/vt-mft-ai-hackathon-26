from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException

from app.core.roles import require_role
from app.models.sprint import (
    CalendarEvent,
    PublishSprintRequest,
    PublishSprintResponse,
    SprintPlan,
    SprintPlanRequest,
    TeamRosterResponse
)
from app.models.insights import (
    BlockerReport,
    SearchResults,
    SprintHealth,
    TeamWorkload,
    VelocityInfo,
    WorkItemDetail,
)
from app.services.sprint_planning_service import (
    generate_plan,
    publish_plan,
    save_plan_edits,
    to_calendar_events,
    fetch_team_roster
)
from app.services import sprint_analytics_service as analytics
from app.controller.sprintforge_controller import fetch_iterations
from app.mcp.azure_devops import list_project_teams, list_projects, get_team_capacity

router = APIRouter(
    prefix="/api/sprint",
    tags=["sprint"],
    dependencies=[Depends(require_role("manager"))],
)


@router.get("/projects")
async def projects():
    try:
        projects = await list_projects()
        return [
            {"id": p.get("id"), "name": p.get("name")}
            for p in projects
            if p.get("name")
        ]
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/teams")
async def teams(project: str):
    try:
        return await list_project_teams(project)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/iterations", response_model=dict[str, str])
async def iterations(project: str, team: str) -> dict[str, str]:
    try:
        return await fetch_iterations(project, team)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    
@router.post("/team_capacity", response_model=TeamRosterResponse)
async def team_capacity(input: dict) -> TeamRosterResponse:
    try:
        raw = await get_team_capacity(
            input["project"],
            input["team"],
            input["iteration_id"],
        )

        sprint_length_days = int(input.get("sprint_length_days", 10))
        developers = []

        for item in raw.get("teamMembers", []):
            member = item.get("teamMember", {})
            activities = item.get("activities", [])

            capacity_per_day = 0
            if activities:
                capacity_per_day = float(activities[0].get("capacityPerDay") or 0)

            developers.append({
                "id": member.get("id") or member.get("uniqueName"),
                "display_name": member.get("displayName") or member.get("uniqueName"),
                "email": member.get("uniqueName"),
                "available_hours": capacity_per_day * sprint_length_days,
                "skills": [],
            })

        return TeamRosterResponse(
            developers=developers,
            notes=[
                "Capacity is calculated from Azure DevOps capacity per day × sprint length.",
                "Focus area / tech stack is optional and can be filled before generating the plan.",
            ],
        )

    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/generate_sprint_plan", response_model=SprintPlan)
async def generate_sprint_plan(req: SprintPlanRequest) -> SprintPlan:
    try:
        return await generate_plan(req)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.put("/plan", response_model=SprintPlan)
async def update_plan(plan: SprintPlan) -> SprintPlan:
    """Persist manager edits made in the editable table."""
    return await save_plan_edits(plan)


@router.post("/plan/calendar", response_model=list[CalendarEvent])
async def plan_calendar(plan: SprintPlan, start: date | None = None) -> list[CalendarEvent]:
    return to_calendar_events(plan, start)


@router.post("/publish", response_model=PublishSprintResponse)
async def publish(req: PublishSprintRequest) -> PublishSprintResponse:
    try:
        return await publish_plan(req)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# SprintForge Scrum-Master insights — deterministic analytics endpoints.
# These run synchronously (FastAPI dispatches sync handlers to a threadpool)
# because the underlying Azure DevOps REST helpers use urllib.
# ---------------------------------------------------------------------------
@router.get("/health", response_model=SprintHealth)
def sprint_health(
    project: str | None = None,
    team: str | None = None,
    iteration_name: str | None = None,
) -> SprintHealth:
    try:
        return analytics.get_sprint_health(project, team, iteration_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/workload", response_model=TeamWorkload)
def workload(
    project: str | None = None,
    team: str | None = None,
    iteration_name: str | None = None,
) -> TeamWorkload:
    try:
        return analytics.get_team_workload(project, team, iteration_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/blockers", response_model=BlockerReport)
def blockers(
    project: str | None = None,
    team: str | None = None,
    iteration_name: str | None = None,
) -> BlockerReport:
    try:
        return analytics.get_blockers(project, team, iteration_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/velocity", response_model=VelocityInfo)
def velocity(
    project: str | None = None,
    team: str | None = None,
    history_count: int = 5,
) -> VelocityInfo:
    try:
        return analytics.get_velocity(project, team, history_count)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/search", response_model=SearchResults)
def search(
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
) -> SearchResults:
    try:
        return analytics.search_work_items(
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
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/work-item/{work_item_id}", response_model=WorkItemDetail)
def work_item_detail(work_item_id: int, project: str | None = None) -> WorkItemDetail:
    try:
        return analytics.get_work_item_detail(work_item_id, project)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/report")
def report(
    kind: str = "sprint_health",
    project: str | None = None,
    team: str | None = None,
    iteration_name: str | None = None,
) -> dict[str, str]:
    try:
        return {"kind": kind, "markdown": analytics.build_report(kind, project, team, iteration_name)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc
