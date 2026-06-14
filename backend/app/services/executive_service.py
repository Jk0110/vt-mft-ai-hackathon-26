"""ExecPulse — dashboard + project-wide chat services."""
from __future__ import annotations

import asyncio
import json
import logging
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

from app.agents.base import AgentContext
from app.agents.execpulse_agent import get_execpulse_agent
from app.config import get_settings
from app.mcp import azure_devops as ado
from app.models.executive import (
    BacklogSummary,
    BillingSummary,
    BuildHealth,
    BuildPoint,
    BurndownPoint,
    ExecChatRequest,
    ExecChatResponse,
    ExecutiveDashboard,
    KPI,
    Milestone,
    MilestoneSummary,
    RiskItem,
    SprintSnapshot,
    TeamMember,
    UpcomingItem,
    VelocityPoint,
    WorkflowBucket,
)
from app.models.insights import SprintHealth as AnalyticsSprintHealth

log = logging.getLogger(__name__)


_STATE_BUCKETS = ("New", "Active", "Resolved", "Closed", "Removed")
# Case-insensitive sets — different ADO process templates use different state
# names (Agile: New/Active/Resolved/Closed, Scrum: New/Approved/Committed/Done,
# Basic: To Do/Doing/Done, plus custom variants like Open/In Progress).
_DONE_STATES = {
    "closed", "done", "resolved", "completed", "verified", "accepted", "ready for release",
}
_ACTIVE_STATES = {
    "active", "committed", "in progress", "doing", "approved", "in review",
    "ready for review", "ready for test", "testing",
}
_NEW_STATES = {
    "new", "to do", "todo", "open", "proposed", "backlog", "ready",
}
_REMOVED_STATES = {"removed", "cancelled", "canceled", "rejected", "wont do", "won't do"}
_BLOCKED_TAGS = {"blocked", "impediment", "at-risk"}


def _norm_state(value: Any) -> str:
    return str(value or "").strip().lower()


def _is_done(value: Any) -> bool:
    return _norm_state(value) in _DONE_STATES


def _is_active(value: Any) -> bool:
    return _norm_state(value) in _ACTIVE_STATES


def _is_removed(value: Any) -> bool:
    return _norm_state(value) in _REMOVED_STATES


def _bucket_state(value: Any) -> str:
    """Map any raw ADO state into one of the 5 canonical dashboard buckets."""
    n = _norm_state(value)
    if not n:
        return "Unknown"
    if n in _DONE_STATES:
        return "Closed" if n in {"closed", "completed"} else "Resolved"
    if n in _ACTIVE_STATES:
        return "Active"
    if n in _REMOVED_STATES:
        return "Removed"
    return "New"


# ---------------------------------------------------------------------------
# Field helpers — robust extraction even if MCP returns minimal payloads.
# ---------------------------------------------------------------------------
def _items(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, dict):
        return list(raw.get("workItems") or raw.get("value") or [])
    if isinstance(raw, list):
        return raw
    return []


def _fields(item: dict[str, Any]) -> dict[str, Any]:
    return item.get("fields") or {}


def _f(item: dict[str, Any], key: str, default: Any = None) -> Any:
    return _fields(item).get(key, default)


def _identity_name(value: Any) -> str | None:
    if isinstance(value, dict):
        return value.get("displayName") or value.get("uniqueName")
    if isinstance(value, str):
        return value
    return None


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        if value is None or value == "":
            return default
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _parse_date(value: Any) -> datetime | None:
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        try:
            return datetime.fromisoformat(text.split("T")[0])
        except ValueError:
            return None


def _short_date(dt: datetime | None) -> str | None:
    if not dt:
        return None
    return dt.date().isoformat()


# ---------------------------------------------------------------------------
# Async wrapper helpers
# ---------------------------------------------------------------------------
async def _safe_query(
    project: str,
    wiql: str,
    label: str,
    fields: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Run a WIQL query via direct ADO REST (more reliable than MCP) and return
    hydrated work items in the standard ``[{id, fields}]`` shape."""
    from app.agents.tools import ado_rest as _ado_rest_sync

    try:
        ids = await asyncio.to_thread(_ado_rest_sync.run_wiql, project, wiql)
    except Exception as exc:  # noqa: BLE001
        log.warning("REST WIQL (%s) failed: %s", label, exc)
        return []
    if not ids:
        return []
    try:
        return await asyncio.to_thread(_ado_rest_sync.get_work_items_batch, ids, fields)
    except Exception as exc:  # noqa: BLE001
        log.warning("REST batch fetch (%s) failed: %s", label, exc)
        return []


async def _safe_count(project: str, wiql: str, label: str) -> int:
    """Run a WIQL and return only the matching id count — used for workflow buckets."""
    from app.agents.tools import ado_rest as _ado_rest_sync

    try:
        ids = await asyncio.to_thread(_ado_rest_sync.run_wiql, project, wiql)
        return len(ids)
    except Exception as exc:  # noqa: BLE001
        log.warning("REST WIQL count (%s) failed: %s", label, exc)
        return 0


async def _safe_call(coro, label: str, default: Any) -> Any:
    try:
        return await coro
    except Exception as exc:  # noqa: BLE001
        log.warning("%s failed: %s", label, exc)
        return default


async def _safe_thread(fn, label: str, default: Any, *args, **kwargs) -> Any:
    """Run a synchronous analytics function in a thread pool and swallow errors."""
    try:
        return await asyncio.to_thread(fn, *args, **kwargs)
    except Exception as exc:  # noqa: BLE001
        log.warning("%s (thread) failed: %s", label, exc)
        return default


def _rest_get_recent_builds(project: str, top: int = 50) -> list[dict[str, Any]]:
    """Direct ADO REST call for recent builds (avoids unreliable MCP path)."""
    from app.agents.tools.ado_rest import _request  # type: ignore[attr-defined]
    from urllib.parse import quote as _q

    data, _ = _request(
        "GET",
        f"{_q(project, safe='')}/_apis/build/builds?$top={int(top)}&api-version=7.1",
    )
    if isinstance(data, dict):
        return list(data.get("value") or [])
    if isinstance(data, list):
        return data
    return []


# ---------------------------------------------------------------------------
# Iteration discovery
# ---------------------------------------------------------------------------
async def _discover_current_iteration(project: str) -> dict[str, Any] | None:
    """Discover the active iteration — tries REST-based analytics first (fastest),
    then falls back to MCP iteration scan across all teams."""
    from app.agents.tools import ado_rest as _ado_rest_sync

    # Fast path: use default team from config with direct REST
    default_team = (get_settings().ado_default_team or "").strip()
    if default_team:
        it = await _safe_thread(
            _ado_rest_sync.get_current_iteration,
            "get_current_iteration",
            None,
            project,
            default_team,
        )
        if isinstance(it, dict) and it.get("path"):
            it["_team"] = default_team
            return it

    # Fallback: scan first few teams via MCP
    teams = await _safe_call(ado.list_project_teams(project), "list_project_teams", [])
    if isinstance(teams, dict):
        teams = teams.get("value", [])
    if not isinstance(teams, list) or not teams:
        return None

    now = datetime.now(timezone.utc)
    best: tuple[dict[str, Any], datetime] | None = None
    for team in teams[:5]:
        team_name = team.get("name") if isinstance(team, dict) else None
        if not team_name:
            continue
        iters = await _safe_call(ado.list_iterations(project, team_name), "list_iterations", [])
        if isinstance(iters, dict):
            iters = iters.get("value", [])
        if not isinstance(iters, list):
            continue
        for it in iters:
            attrs = it.get("attributes") if isinstance(it, dict) else None
            start = _parse_date(attrs.get("startDate") if attrs else None)
            finish = _parse_date(attrs.get("finishDate") if attrs else None)
            if start and finish and start <= now <= finish:
                it["_team"] = team_name
                return it
            if finish and finish >= now:
                if best is None or finish < best[1]:
                    best = (it, finish)
    if best is not None:
        best[0]["_team"] = best[0].get("_team", "")
        return best[0]
    return None


# ---------------------------------------------------------------------------
# Map analytics-service SprintHealth → executive SprintSnapshot
# ---------------------------------------------------------------------------
def _map_sprint_health(sh: AnalyticsSprintHealth) -> SprintSnapshot:
    if sh.on_track is False:
        health = "red" if sh.blocked_items >= 2 else "amber"
    elif sh.on_track is True:
        health = "green"
    else:
        health = "amber"

    return SprintSnapshot(
        name=sh.iteration_name or None,
        path=sh.iteration_path or None,
        start_date=sh.start_date,
        end_date=sh.end_date,
        days_remaining=sh.days_remaining,
        progress_pct=sh.completion_pct,
        planned_items=sh.total_items,
        completed_items=sh.completed_items,
        in_progress_items=sh.active_items,
        blocked_items=sh.blocked_items,
        at_risk=sh.on_track is False,
        health=health,
        summary=(
            f"{sh.completed_items}/{sh.total_items} done · {sh.active_items} active · "
            f"{sh.blocked_items} blocked · {sh.on_track_reason}"
        ),
    )


# ---------------------------------------------------------------------------
# Dashboard builder
# ---------------------------------------------------------------------------
async def build_dashboard(project: str) -> ExecutiveDashboard:
    """Compose a full leadership-grade dashboard from Azure DevOps signals."""
    if not project:
        return ExecutiveDashboard(project="", generated_at=datetime.utcnow().isoformat())

    from app.services import sprint_analytics_service as analytics

    default_team = (get_settings().ado_default_team or "").strip()

    bugs_task = _safe_query(
        project,
        "SELECT [System.Id] FROM WorkItems "
        f"WHERE [System.TeamProject] = '{project}' "
        "AND [System.WorkItemType] = 'Bug' "
        "AND [System.State] NOT IN ('Closed', 'Done', 'Resolved', 'Completed', 'Removed') "
        "ORDER BY [Microsoft.VSTS.Common.Priority] ASC",
        "bugs",
        fields=[
            "System.Id",
            "System.Title",
            "System.AssignedTo",
            "System.State",
            "System.WorkItemType",
            "Microsoft.VSTS.Common.Severity",
            "Microsoft.VSTS.Common.Priority",
        ],
    )

    epics_task = _safe_query(
        project,
        "SELECT [System.Id] FROM WorkItems "
        f"WHERE [System.TeamProject] = '{project}' "
        "AND [System.WorkItemType] IN ('Epic', 'Feature') "
        "ORDER BY [System.ChangedDate] DESC",
        "epics_features",
        fields=[
            "System.Id",
            "System.Title",
            "System.State",
            "System.WorkItemType",
            "System.AssignedTo",
            "Microsoft.VSTS.Scheduling.TargetDate",
            "Microsoft.VSTS.Common.ClosedDate",
        ],
    )

    recent_changes_task = _safe_query(
        project,
        "SELECT [System.Id] FROM WorkItems "
        f"WHERE [System.TeamProject] = '{project}' "
        "AND [System.WorkItemType] IN ('User Story', 'Product Backlog Item', "
        "'Task', 'Bug', 'Feature', 'Issue', 'Epic') "
        "ORDER BY [System.ChangedDate] DESC",
        "recent_changes",
    )

    builds_task = _safe_thread(
        _rest_get_recent_builds,
        "rest_recent_builds",
        [],
        project,
        50,
    )

    # REST-based analytics (richer data, uses direct ADO REST not MCP)
    async def _noop() -> None:
        return None

    analytics_sprint_task: asyncio.Future[Any] = asyncio.ensure_future(
        _safe_thread(
            analytics.get_sprint_health,
            "analytics.get_sprint_health",
            None,
            project,
            default_team or None,
        )
    ) if default_team else asyncio.ensure_future(_noop())

    analytics_velocity_task: asyncio.Future[Any] = asyncio.ensure_future(
        _safe_thread(
            analytics.get_velocity,
            "analytics.get_velocity",
            None,
            project,
            default_team or None,
        )
    ) if default_team else asyncio.ensure_future(_noop())

    analytics_workload_task: asyncio.Future[Any] = asyncio.ensure_future(
        _safe_thread(
            analytics.get_team_workload,
            "analytics.get_team_workload",
            None,
            project,
            default_team or None,
        )
    ) if default_team else asyncio.ensure_future(_noop())

    iteration_task = _discover_current_iteration(project)

    (
        bugs_items,
        epic_items,
        all_items,
        builds_raw,
        analytics_sprint_raw,
        analytics_velocity_raw,
        analytics_workload_raw,
        iteration,
    ) = await asyncio.gather(
        bugs_task,
        epics_task,
        recent_changes_task,
        builds_task,
        analytics_sprint_task,
        analytics_velocity_task,
        analytics_workload_task,
        iteration_task,
    )

    # ---- Workflow + KPIs ----
    # Derive buckets from the full work-item snapshot so every ADO process
    # template (Agile / Scrum / Basic / custom) is handled, and the donut
    # shows the project's actual state names instead of empty hard-coded ones.
    state_counter: Counter[str] = Counter()
    canonical_counter: Counter[str] = Counter()
    for raw in all_items:
        raw_state = str(_f(raw, "System.State", "") or "Unknown").strip() or "Unknown"
        state_counter[raw_state] += 1
        canonical_counter[_bucket_state(raw_state)] += 1

    # Keep canonical buckets (Active / New / Resolved / Closed / Removed) for
    # downstream KPI math, but expose the *real* state labels in the donut.
    workflow: list[WorkflowBucket] = [
        WorkflowBucket(state=state, count=count)
        for state, count in sorted(state_counter.items(), key=lambda kv: -kv[1])
    ]
    total = sum(state_counter.values())
    closed = canonical_counter.get("Closed", 0) + canonical_counter.get("Resolved", 0)
    active = canonical_counter.get("Active", 0)
    new_count = canonical_counter.get("New", 0)
    completion_pct = round(closed / total * 100, 1) if total else 0.0

    # ---- Sprint snapshot + burndown ----
    # Prefer the rich REST-based analytics result; fall back to MCP iteration data.
    sprint = SprintSnapshot()
    burndown: list[BurndownPoint] = []
    iteration_path: str | None = None

    if analytics_sprint_raw is not None and isinstance(analytics_sprint_raw, AnalyticsSprintHealth):
        sprint = _map_sprint_health(analytics_sprint_raw)
        iteration_path = sprint.path
    elif iteration:
        attrs = iteration.get("attributes") or {}
        start = _parse_date(attrs.get("startDate"))
        finish = _parse_date(attrs.get("finishDate"))
        sprint.name = iteration.get("name") or iteration.get("path")
        sprint.path = iteration.get("path")
        sprint.start_date = _short_date(start)
        sprint.end_date = _short_date(finish)
        if finish:
            now = datetime.now(timezone.utc)
            sprint.days_remaining = max(0, (finish.date() - now.date()).days)
        iteration_path = iteration.get("path")

    sprint_items = [
        it
        for it in all_items
        if iteration_path
        and str(_f(it, "System.IterationPath", "")) == str(iteration_path)
    ]
    if sprint_items:
        completed = sum(1 for it in sprint_items if _is_done(_f(it, "System.State")))
        in_progress = sum(1 for it in sprint_items if _is_active(_f(it, "System.State")))
        blocked = sum(
            1
            for it in sprint_items
            if any(t.strip().lower() in _BLOCKED_TAGS for t in str(_f(it, "System.Tags", "")).split(";"))
        )
        sprint.planned_items = len(sprint_items)
        sprint.completed_items = completed
        sprint.in_progress_items = in_progress
        sprint.blocked_items = blocked
        sprint.progress_pct = round(completed / len(sprint_items) * 100, 1) if sprint_items else 0.0
        # health heuristic
        days_left = sprint.days_remaining or 0
        expected = max(0.0, 100.0 - (days_left / 14.0) * 100.0) if sprint.end_date else sprint.progress_pct
        if sprint.progress_pct < expected - 25 or blocked >= 3:
            sprint.health = "red"
            sprint.at_risk = True
        elif sprint.progress_pct < expected - 10 or blocked >= 1:
            sprint.health = "amber"
        else:
            sprint.health = "green"
        sprint.summary = (
            f"{completed}/{sprint.planned_items} items done · {in_progress} in flight · "
            f"{blocked} blocked"
        )

        # Synthesised burndown using current snapshot (real burndown needs daily revisions)
        days = max(1, ((_parse_date(sprint.end_date) or datetime.utcnow()) - (_parse_date(sprint.start_date) or datetime.utcnow())).days)
        ideal_step = sprint.planned_items / days if days else sprint.planned_items
        for d in range(days + 1):
            burndown.append(
                BurndownPoint(
                    day=f"D{d}",
                    ideal=max(0.0, sprint.planned_items - ideal_step * d),
                    remaining=max(0.0, sprint.planned_items - (sprint.completed_items * d / days)),
                )
            )

    if not burndown:
        # Fallback synthetic burndown so the chart still renders
        baseline = total or 10
        burndown = [
            BurndownPoint(
                day=f"D{i}",
                ideal=max(0.0, baseline - (i * baseline / 10)),
                remaining=max(0.0, baseline - (i * baseline / 10)),
            )
            for i in range(11)
        ]

    # ---- Velocity (prefer analytics service, fall back to iteration-path bucketing) ----
    velocity: list[VelocityPoint] = []
    if analytics_velocity_raw is not None and hasattr(analytics_velocity_raw, "history"):
        from app.models.insights import VelocityInfo as _AnalyticsVelocity
        if isinstance(analytics_velocity_raw, _AnalyticsVelocity):
            for v in analytics_velocity_raw.history:
                velocity.append(
                    VelocityPoint(
                        sprint=v.iteration_name or "?",
                        planned=v.completed_items,
                        completed=v.completed_items,
                    )
                )
            # Include current sprint in velocity chart
            if analytics_velocity_raw.current:
                cv = analytics_velocity_raw.current
                velocity.append(
                    VelocityPoint(
                        sprint=f"{cv.iteration_name} (current)",
                        planned=sprint.planned_items,
                        completed=cv.completed_items,
                    )
                )

    if not velocity:
        # Fallback: bucket items by iteration path from MCP query
        iteration_buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for it in all_items:
            ipath = str(_f(it, "System.IterationPath", "")).strip()
            if ipath and "\\" in ipath:
                iteration_buckets[ipath].append(it)
        sorted_paths = sorted(iteration_buckets.keys(), key=lambda p: p.lower())[-6:]
        for ipath in sorted_paths:
            items = iteration_buckets[ipath]
            completed_count = sum(1 for it in items if _is_done(_f(it, "System.State")))
            velocity.append(
                VelocityPoint(
                    sprint=ipath.split("\\")[-1],
                    planned=len(items),
                    completed=completed_count,
                )
            )

    # ---- Risks (open bugs) ----
    risks: list[RiskItem] = []
    for raw in bugs_items[:8]:
        prio = _safe_int(_f(raw, "Microsoft.VSTS.Common.Priority"), 3)
        sev_text = str(_f(raw, "Microsoft.VSTS.Common.Severity", "")).lower()
        if "1" in sev_text or "critical" in sev_text or prio <= 1:
            severity = "critical"
        elif "2" in sev_text or "high" in sev_text or prio == 2:
            severity = "high"
        else:
            severity = "medium"
        risks.append(
            RiskItem(
                id=str(raw.get("id", "")),
                title=str(_f(raw, "System.Title", "Untitled")),
                severity=severity,
                owner=_identity_name(_f(raw, "System.AssignedTo")),
                type=str(_f(raw, "System.WorkItemType", "Bug")),
                state=str(_f(raw, "System.State", "")),
            )
        )

    # ---- Builds ----
    build_list: list[dict[str, Any]] = []
    if isinstance(builds_raw, list):
        build_list = builds_raw
    elif isinstance(builds_raw, dict):
        build_list = builds_raw.get("value", [])

    succeeded = failed = running = 0
    last_24h = 0
    durations: list[float] = []
    by_day: dict[str, dict[str, int]] = defaultdict(lambda: {"succeeded": 0, "failed": 0})
    cutoff_24h = datetime.now(timezone.utc) - timedelta(hours=24)
    for b in build_list:
        result = str(b.get("result") or "").lower()
        status = str(b.get("status") or "").lower()
        finish = _parse_date(b.get("finishTime")) or _parse_date(b.get("queueTime"))
        if status in {"inprogress", "notstarted", "postponed"}:
            running += 1
        if result == "succeeded":
            succeeded += 1
        elif result in {"failed", "canceled", "partiallysucceeded"}:
            failed += 1
        if finish and finish >= cutoff_24h:
            last_24h += 1
        start = _parse_date(b.get("startTime")) or _parse_date(b.get("queueTime"))
        if start and finish and finish >= start:
            durations.append((finish - start).total_seconds() / 60.0)
        if finish:
            day = finish.date().isoformat()
            if result == "succeeded":
                by_day[day]["succeeded"] += 1
            elif result:
                by_day[day]["failed"] += 1

    success_rate = round(succeeded / (succeeded + failed) * 100, 1) if (succeeded + failed) else 0.0
    trend = [
        BuildPoint(date=day, succeeded=v["succeeded"], failed=v["failed"])
        for day, v in sorted(by_day.items())[-14:]
    ]
    builds_health = BuildHealth(
        total=len(build_list),
        succeeded=succeeded,
        failed=failed,
        running=running,
        success_rate_pct=success_rate,
        last_24h=last_24h,
        avg_duration_min=round(sum(durations) / len(durations), 1) if durations else None,
        trend=trend,
    )

    # ---- Milestones (Epics / Features) ----
    delivered: list[Milestone] = []
    upcoming_ms: list[Milestone] = []
    in_flight_ms: list[Milestone] = []
    horizon_recent = datetime.now(timezone.utc) - timedelta(days=45)
    horizon_future = datetime.now(timezone.utc) + timedelta(days=90)
    for raw in epic_items:
        state = str(_f(raw, "System.State", ""))
        closed_dt = _parse_date(_f(raw, "Microsoft.VSTS.Common.ClosedDate"))
        target_dt = _parse_date(_f(raw, "Microsoft.VSTS.Scheduling.TargetDate"))
        m = Milestone(
            id=str(raw.get("id", "")),
            title=str(_f(raw, "System.Title", "Untitled")),
            type=str(_f(raw, "System.WorkItemType", "")),
            state=state,
            owner=_identity_name(_f(raw, "System.AssignedTo")),
            due_date=_short_date(target_dt or closed_dt),
        )
        if _is_done(state) and closed_dt and closed_dt >= horizon_recent:
            delivered.append(m)
        elif _is_active(state):
            in_flight_ms.append(m)
        elif target_dt and horizon_recent <= target_dt <= horizon_future:
            upcoming_ms.append(m)
        elif not _is_removed(state):
            upcoming_ms.append(m)

    delivered.sort(key=lambda x: x.due_date or "", reverse=True)
    upcoming_ms.sort(key=lambda x: x.due_date or "9999")
    milestones = MilestoneSummary(
        delivered=delivered[:8],
        upcoming=upcoming_ms[:8],
        in_flight=in_flight_ms[:8],
    )

    # ---- Team workload aggregation ----
    by_owner: dict[str, dict[str, float]] = defaultdict(
        lambda: {
            "active": 0.0,
            "completed": 0.0,
            "bugs": 0.0,
            "remaining_hours": 0.0,
            "completed_hours": 0.0,
        }
    )
    for raw in all_items:
        owner = _identity_name(_f(raw, "System.AssignedTo")) or "Unassigned"
        bucket = by_owner[owner]
        state = _f(raw, "System.State")
        wtype = _f(raw, "System.WorkItemType")
        rem = _safe_float(_f(raw, "Microsoft.VSTS.Scheduling.RemainingWork"))
        comp = _safe_float(_f(raw, "Microsoft.VSTS.Scheduling.CompletedWork"))
        if _is_done(state):
            bucket["completed"] += 1
            bucket["completed_hours"] += comp
        else:
            bucket["active"] += 1
            bucket["remaining_hours"] += rem
        if wtype == "Bug" and not _is_done(state):
            bucket["bugs"] += 1

    # Prefer analytics workload (uses capacity data from ADO REST)
    team: list[TeamMember] = []
    from app.models.insights import TeamWorkload as _AnalyticsTeamWorkload
    if analytics_workload_raw is not None and isinstance(analytics_workload_raw, _AnalyticsTeamWorkload):
        for a in analytics_workload_raw.assignments:
            # Merge bug count from our own MCP data
            mcp_bugs = int(by_owner.get(a.assignee, {}).get("bugs", 0))
            team.append(
                TeamMember(
                    display_name=a.assignee,
                    active_items=a.active_count,
                    completed_items=a.completed_count,
                    bugs=mcp_bugs,
                    hours_remaining=round(a.remaining_hours, 1),
                    hours_completed=0.0,
                    capacity_hours=round(a.capacity_hours, 1),
                    utilization_pct=round(a.utilization_pct or 0.0, 1),
                )
            )
    else:
        for owner, b in sorted(by_owner.items(), key=lambda kv: kv[1]["active"] + kv[1]["completed"], reverse=True):
            if owner == "Unassigned" and not (b["active"] or b["completed"]):
                continue
            utilization = 0.0
            if b["remaining_hours"] + b["completed_hours"]:
                utilization = round(
                    b["completed_hours"] / (b["remaining_hours"] + b["completed_hours"]) * 100,
                    1,
                )
            team.append(
                TeamMember(
                    display_name=owner,
                    active_items=int(b["active"]),
                    completed_items=int(b["completed"]),
                    bugs=int(b["bugs"]),
                    hours_remaining=round(b["remaining_hours"], 1),
                    hours_completed=round(b["completed_hours"], 1),
                    capacity_hours=0.0,
                    utilization_pct=utilization,
                )
            )
    team = team[:12]

    # ---- Billing / hours ----
    total_estimated = 0.0
    total_completed = 0.0
    total_remaining = 0.0
    sprint_estimated = 0.0
    sprint_completed = 0.0
    for raw in all_items:
        est = _safe_float(_f(raw, "Microsoft.VSTS.Scheduling.OriginalEstimate"))
        rem = _safe_float(_f(raw, "Microsoft.VSTS.Scheduling.RemainingWork"))
        comp = _safe_float(_f(raw, "Microsoft.VSTS.Scheduling.CompletedWork"))
        total_estimated += est
        total_completed += comp
        total_remaining += rem
        if iteration_path and str(_f(raw, "System.IterationPath", "")) == str(iteration_path):
            sprint_estimated += est
            sprint_completed += comp
    burn = round(total_completed / total_estimated * 100, 1) if total_estimated else 0.0
    billing = BillingSummary(
        total_estimated_hours=round(total_estimated, 1),
        completed_hours=round(total_completed, 1),
        remaining_hours=round(total_remaining, 1),
        capacity_hours=0.0,
        burn_pct=burn,
        over_budget=total_completed > total_estimated and total_estimated > 0,
        sprint_estimated_hours=round(sprint_estimated, 1),
        sprint_completed_hours=round(sprint_completed, 1),
    )

    # ---- Backlog summary ----
    type_counter: Counter[str] = Counter()
    unassigned = 0
    high_prio = 0
    for raw in all_items:
        wtype = str(_f(raw, "System.WorkItemType", "Other"))
        type_counter[wtype] += 1
        if not _identity_name(_f(raw, "System.AssignedTo")):
            unassigned += 1
        prio = _safe_int(_f(raw, "Microsoft.VSTS.Common.Priority"), 99)
        if prio <= 2:
            high_prio += 1
    backlog = BacklogSummary(
        total=len(all_items),
        by_type=dict(type_counter),
        unassigned=unassigned,
        high_priority=high_prio,
    )

    # ---- Upcoming work (next sprint or unscheduled high-priority) ----
    upcoming: list[UpcomingItem] = []
    for raw in all_items[:120]:
        state = _f(raw, "System.State")
        if _is_done(state) or _is_removed(state):
            continue
        ipath = str(_f(raw, "System.IterationPath", ""))
        if iteration_path and ipath == iteration_path:
            continue  # already in current sprint snapshot
        upcoming.append(
            UpcomingItem(
                id=str(raw.get("id", "")),
                title=str(_f(raw, "System.Title", "Untitled")),
                type=str(_f(raw, "System.WorkItemType", "")),
                state=str(state or ""),
                owner=_identity_name(_f(raw, "System.AssignedTo")),
                iteration=ipath.split("\\")[-1] if ipath else None,
                priority=_safe_int(_f(raw, "Microsoft.VSTS.Common.Priority"), 0) or None,
                estimate_hours=_safe_float(_f(raw, "Microsoft.VSTS.Scheduling.OriginalEstimate")) or None,
            )
        )
        if len(upcoming) >= 12:
            break

    # ---- KPI strip ----
    open_count = total - closed
    bug_count = sum(1 for r in risks if r.state and not _is_done(r.state))

    def _trend_state(value: float, ok: float, warn: float) -> str:
        if value <= ok:
            return "green"
        if value <= warn:
            return "amber"
        return "red"

    kpis: list[KPI] = [
        KPI(
            label="Sprint progress",
            value=sprint.progress_pct if sprint.planned_items else 0,
            unit="%",
            status=sprint.health,
            hint=sprint.summary or "No active sprint detected",
            icon="Target",
        ),
        KPI(
            label="Active work",
            value=active + new_count,
            status=_trend_state(open_count, total * 0.6, total * 0.85) if total else "green",
            hint=f"{active} active · {new_count} new",
            icon="ListChecks",
        ),
        KPI(
            label="Open bugs",
            value=len(bugs_items),
            status="red" if len(bugs_items) > 5 else ("amber" if len(bugs_items) else "green"),
            hint=f"{bug_count} unresolved",
            icon="Bug",
        ),
        KPI(
            label="Build success",
            value=builds_health.success_rate_pct,
            unit="%",
            status="green" if builds_health.success_rate_pct >= 90 else ("amber" if builds_health.success_rate_pct >= 75 else "red"),
            hint=f"{builds_health.last_24h} runs in 24h",
            icon="Rocket",
        ),
        KPI(
            label="Completion",
            value=completion_pct,
            unit="%",
            status="green" if completion_pct >= 60 else ("amber" if completion_pct >= 30 else "red"),
            hint=f"{closed} of {total} items closed",
            icon="CheckCircle2",
        ),
        KPI(
            label="Hours burned",
            value=billing.completed_hours,
            unit="h",
            status="red" if billing.over_budget else ("amber" if billing.burn_pct >= 80 else "green"),
            hint=(
                f"{billing.burn_pct}% of {billing.total_estimated_hours}h budget"
                if billing.total_estimated_hours
                else "No estimates captured"
            ),
            icon="Wallet",
        ),
        KPI(
            label="Team size",
            value=len([m for m in team if m.display_name != "Unassigned"]),
            status="green",
            hint=f"{backlog.unassigned} unassigned items" if backlog.unassigned else "All items owned",
            icon="Users",
        ),
        KPI(
            label="Milestones in flight",
            value=len(milestones.in_flight),
            status="green" if milestones.in_flight else "amber",
            hint=f"{len(milestones.delivered)} delivered · {len(milestones.upcoming)} upcoming",
            icon="Flag",
        ),
    ]

    return ExecutiveDashboard(
        project=project,
        generated_at=datetime.utcnow().isoformat(),
        kpis=kpis,
        sprint=sprint,
        burndown=burndown,
        workflow=workflow,
        velocity=velocity,
        builds=builds_health,
        risks=risks[:6],
        milestones=milestones,
        team=team,
        billing=billing,
        backlog=backlog,
        upcoming=upcoming,
        recent_builds=build_list[:10],
    )


# ---------------------------------------------------------------------------
# Grounded chat
# ---------------------------------------------------------------------------
def _summarize_dashboard_for_chat(dash: ExecutiveDashboard) -> dict[str, Any]:
    """Compact, model-friendly snapshot of the dashboard for grounding."""
    return {
        "project": dash.project,
        "generated_at": dash.generated_at,
        "sprint": dash.sprint.model_dump(),
        "kpis": [k.model_dump() for k in dash.kpis],
        "workflow": [w.model_dump() for w in dash.workflow],
        "velocity": [v.model_dump() for v in dash.velocity],
        "builds": dash.builds.model_dump(),
        "risks": [r.model_dump() for r in dash.risks],
        "milestones": dash.milestones.model_dump(),
        "team": [t.model_dump() for t in dash.team[:10]],
        "billing": dash.billing.model_dump(),
        "backlog": dash.backlog.model_dump(),
        "upcoming": [u.model_dump() for u in dash.upcoming[:10]],
    }


async def answer_question(req: ExecChatRequest) -> ExecChatResponse:
    """Answer a leadership question grounded on the live dashboard snapshot."""
    from app.services import sprint_analytics_service as analytics

    default_team = (get_settings().ado_default_team or "").strip()

    dashboard = await _safe_call(build_dashboard(req.project), "build_dashboard", None)
    grounding: dict[str, Any] = {}
    if dashboard is not None:
        grounding = _summarize_dashboard_for_chat(dashboard)

    # Enrich with detailed sprint health (blockers, aging, at-risk items)
    if default_team:
        sh = await _safe_thread(
            analytics.get_sprint_health,
            "chat.analytics.get_sprint_health",
            None,
            req.project,
            default_team,
        )
        if sh is not None:
            grounding["sprint_detail"] = sh.model_dump()

    # Add a slice of recent work items so the agent can answer narrow questions.
    try:
        items = await _safe_query(
            req.project,
            "SELECT [System.Id] FROM WorkItems "
            f"WHERE [System.TeamProject] = '{req.project}' "
            "ORDER BY [System.ChangedDate] DESC",
            "chat.recent_work_items",
        )
        items = items[:30]
        grounding["recent_work_items"] = [
            {
                "id": it.get("id"),
                "title": _f(it, "System.Title"),
                "state": _f(it, "System.State"),
                "type": _f(it, "System.WorkItemType"),
                "owner": _identity_name(_f(it, "System.AssignedTo")),
                "iteration": _f(it, "System.IterationPath"),
            }
            for it in items
        ]
    except Exception as exc:  # noqa: BLE001
        log.warning("recent work items fetch failed: %s", exc)

    agent = get_execpulse_agent()
    ctx = AgentContext(
        persona="ExecPulse",
        project=req.project,
        history=[t.model_dump() for t in req.history],
    )

    prompt = (
        f"Project: {req.project}\n"
        f"Leadership question: {req.message}\n\n"
        "Answer in 4–8 short sentences using markdown. Lead with the headline number, "
        "then call out 1–3 supporting metrics (sprint progress, build success, hours, risks). "
        "Quote concrete numbers from the JSON snapshot below and reference the source "
        "in parentheses, e.g. (sprint), (builds), (risks), (sprint_detail).\n\n"
        f"Snapshot JSON:\n{json.dumps(grounding, default=str)[:32000]}"
    )
    answer = await agent.chat(prompt, ctx, temperature=0.3)
    return ExecChatResponse(answer=answer, citations=[])

