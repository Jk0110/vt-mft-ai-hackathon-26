"""Deterministic sprint analytics — the SprintForge Scrum-Master's source of truth.

Every number the assistant reports (completion %, blocked counts, workload,
velocity) is computed here from live Azure DevOps data via the REST helpers in
``app.agents.tools.ado_rest``. The LLM never invents these figures; it calls
these functions (through the sprint tools) and narrates the result.

All functions are synchronous because the underlying ADO REST helpers use
``urllib``. They are safe to call from ``@tool`` functions and from FastAPI
routes (FastAPI runs sync endpoints in a threadpool).
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Any, Iterable

from app.agents.tools import ado_rest
from app.config import get_settings
from app.models.insights import (
    AssigneeLoad,
    BlockerInfo,
    BlockerReport,
    IterationVelocity,
    SearchResults,
    SprintHealth,
    TeamWorkload,
    TicketRef,
    VelocityInfo,
    WorkItemComment,
    WorkItemDetail,
    WorkItemHistoryEntry,
)

log = logging.getLogger(__name__)

# State buckets. Azure DevOps process templates differ (Agile / Scrum / Basic /
# CMMI) so we match on the common state names case-insensitively.
_DONE_STATES = {"done", "closed", "completed", "resolved"}
_ACTIVE_STATES = {"active", "in progress", "committed", "doing", "approved"}
_REMOVED_STATES = {"removed", "cut", "abandoned"}
# Anything else (New, To Do, Open, Proposed, ...) counts as "open / not started".

_BLOCKED_STATE = "blocked"
_BLOCKED_TAG_HINTS = ("blocked", "blocker", "impediment", "on hold")


# ---------------------------------------------------------------------------
# Defaults & small helpers
# ---------------------------------------------------------------------------
def _resolve_project(project: str | None) -> str:
    p = (project or "").strip() or (get_settings().ado_default_project or "").strip()
    if not p:
        raise ValueError(
            "No Azure DevOps project specified and no default project configured."
        )
    return p


def _resolve_team(team: str | None) -> str:
    t = (team or "").strip() or (get_settings().ado_default_team or "").strip()
    if not t:
        raise ValueError(
            "No Azure DevOps team specified and no default team configured."
        )
    return t


def _parse_dt(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _person_name(value: Any) -> str:
    if isinstance(value, dict):
        return value.get("displayName") or value.get("uniqueName") or "Unassigned"
    if isinstance(value, str) and value.strip():
        return value.strip()
    return "Unassigned"


def _split_tags(value: Any) -> list[str]:
    if not value or not isinstance(value, str):
        return []
    return [t.strip() for t in value.split(";") if t.strip()]


def _as_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _state_bucket(state: str) -> str:
    s = (state or "").strip().lower()
    if s in _DONE_STATES:
        return "done"
    if s in _REMOVED_STATES:
        return "removed"
    if s == _BLOCKED_STATE:
        return "active"  # blocked work is still in-flight, not finished
    if s in _ACTIVE_STATES:
        return "active"
    return "open"


def _to_ticket(project: str, wi: dict[str, Any]) -> TicketRef:
    f = wi.get("fields", {}) if isinstance(wi, dict) else {}
    wid = int(wi.get("id") or f.get("System.Id") or 0)
    return TicketRef(
        id=wid,
        title=f.get("System.Title", "") or "",
        type=f.get("System.WorkItemType", "") or "",
        state=f.get("System.State", "") or "",
        assigned_to=_person_name(f.get("System.AssignedTo")),
        priority=f.get("Microsoft.VSTS.Common.Priority"),
        iteration=f.get("System.IterationPath", "") or "",
        area_path=f.get("System.AreaPath", "") or "",
        tags=_split_tags(f.get("System.Tags")),
        remaining_hours=_as_float(f.get("Microsoft.VSTS.Scheduling.RemainingWork")),
        story_points=(
            _as_float(f.get("Microsoft.VSTS.Scheduling.StoryPoints"))
            if f.get("Microsoft.VSTS.Scheduling.StoryPoints") is not None
            else None
        ),
        changed_date=f.get("System.ChangedDate"),
        url=ado_rest.work_item_url(project, wid),
    )


def _is_blocked(ticket: TicketRef) -> bool:
    if (ticket.state or "").strip().lower() == _BLOCKED_STATE:
        return True
    lowered = [t.lower() for t in ticket.tags]
    return any(hint in tag for tag in lowered for hint in _BLOCKED_TAG_HINTS)


def _working_days(start: date | None, end: date | None) -> int:
    if not start or not end or end < start:
        return 0
    days = 0
    cur = start
    while cur <= end:
        if cur.weekday() < 5:  # Mon-Fri
            days += 1
        cur += timedelta(days=1)
    return days


# ---------------------------------------------------------------------------
# Iteration + work-item fetching
# ---------------------------------------------------------------------------
def _resolve_iteration(
    project: str, team: str, iteration_name: str | None
) -> dict[str, Any] | None:
    """Return an iteration dict (with ``path`` and ``attributes``).

    When ``iteration_name`` is given we match it against the team's iterations;
    otherwise the team's current sprint is used.
    """
    if iteration_name:
        wanted = iteration_name.strip().lower()
        for it in ado_rest.list_team_iterations(project, team):
            name = (it.get("name") or "").strip().lower()
            path = (it.get("path") or "").strip().lower()
            if wanted == name or wanted in path:
                return it
        return None
    return ado_rest.get_current_iteration(project, team)


def _iteration_dates(iteration: dict[str, Any] | None) -> tuple[date | None, date | None]:
    attrs = (iteration or {}).get("attributes") or {}
    start = _parse_dt(attrs.get("startDate"))
    finish = _parse_dt(attrs.get("finishDate"))
    return (start.date() if start else None, finish.date() if finish else None)


def _fetch_iteration_items(
    project: str, iteration_path: str
) -> list[TicketRef]:
    """Return all work items under an iteration path (excludes Removed)."""
    safe_path = iteration_path.replace("'", "''")
    wiql = (
        "SELECT [System.Id] FROM WorkItems "
        f"WHERE [System.TeamProject] = '{project.replace(chr(39), chr(39) * 2)}' "
        f"AND [System.IterationPath] UNDER '{safe_path}' "
        "AND [System.WorkItemType] <> 'Test Case' "
        "ORDER BY [System.ChangedDate] DESC"
    )
    ids = ado_rest.run_wiql(project, wiql)
    items = ado_rest.get_work_items_batch(ids)
    return [_to_ticket(project, wi) for wi in items]


# ---------------------------------------------------------------------------
# 1. Sprint health & progress
# ---------------------------------------------------------------------------
def get_sprint_health(
    project: str | None = None,
    team: str | None = None,
    iteration_name: str | None = None,
) -> SprintHealth:
    project = _resolve_project(project)
    team = _resolve_team(team)
    iteration = _resolve_iteration(project, team, iteration_name)
    if not iteration:
        return SprintHealth(
            project=project,
            team=team,
            on_track_reason="No active sprint is configured for this team.",
        )

    iter_name = iteration.get("name", "") or ""
    iter_path = iteration.get("path", "") or iter_name
    start, end = _iteration_dates(iteration)
    today = date.today()
    days_total = _working_days(start, end)
    days_remaining = _working_days(max(today, start) if start else today, end)

    tickets = _fetch_iteration_items(project, iter_path)
    live = [t for t in tickets if _state_bucket(t.state) != "removed"]

    open_items = active_items = completed_items = blocked_items = 0
    total_hours = remaining_hours = completed_hours = 0.0
    for t in live:
        bucket = _state_bucket(t.state)
        if bucket == "done":
            completed_items += 1
        elif bucket == "active":
            active_items += 1
        else:
            open_items += 1
        if _is_blocked(t):
            blocked_items += 1
        total_hours += t.remaining_hours
        if bucket == "done":
            completed_hours += t.remaining_hours
        else:
            remaining_hours += t.remaining_hours

    total_items = len(live)
    completion_pct = round(100.0 * completed_items / total_items, 1) if total_items else 0.0

    aging_cutoff = today - timedelta(days=get_settings().sprint_aging_days)
    aging: list[TicketRef] = []
    at_risk: list[TicketRef] = []
    for t in live:
        bucket = _state_bucket(t.state)
        if bucket == "done":
            continue
        changed = _parse_dt(t.changed_date)
        if changed and changed.date() <= aging_cutoff:
            aging.append(t)
        if _is_blocked(t) or (t.priority is not None and t.priority <= 1 and bucket != "done"):
            at_risk.append(t)

    # On-track heuristic: remaining work must fit the remaining working days at a
    # nominal 6 productive hours/day across the open item count.
    has_dates = start is not None and end is not None
    on_track: bool | None
    reason: str
    if total_items == 0:
        on_track = None
        reason = "Sprint has no work items yet."
    elif not has_dates:
        # No start/finish dates configured — judge purely on progress + blockers.
        if blocked_items > 0:
            on_track = False
            reason = (
                f"{blocked_items} blocked item(s) need attention; sprint has no "
                "configured dates to forecast against."
            )
        else:
            on_track = None
            reason = (
                f"{completion_pct}% complete. This sprint has no start/finish dates "
                "set, so a burndown forecast isn't available."
            )
    elif days_remaining <= 0:
        on_track = completion_pct >= 100.0
        reason = (
            "Sprint window has closed and all work is done."
            if on_track
            else f"Sprint window closed with {open_items + active_items} item(s) unfinished."
        )
    else:
        # Expected completion if work is evenly burned down.
        elapsed = max(days_total - days_remaining, 0)
        expected_pct = round(100.0 * elapsed / days_total, 1) if days_total else 0.0
        if blocked_items > 0 and blocked_items >= max(1, total_items // 5):
            on_track = False
            reason = f"{blocked_items} blocked item(s) threaten delivery."
        elif completion_pct + 10 < expected_pct:
            on_track = False
            reason = (
                f"Behind burndown: {completion_pct}% done vs ~{expected_pct}% expected "
                f"by day {elapsed} of {days_total}."
            )
        else:
            on_track = True
            reason = (
                f"On pace: {completion_pct}% complete with {days_remaining} working day(s) left."
            )

    return SprintHealth(
        project=project,
        team=team,
        iteration_name=iter_name,
        iteration_path=iter_path,
        start_date=start.isoformat() if start else None,
        end_date=end.isoformat() if end else None,
        days_total=days_total,
        days_remaining=days_remaining,
        total_items=total_items,
        open_items=open_items,
        active_items=active_items,
        completed_items=completed_items,
        blocked_items=blocked_items,
        completion_pct=completion_pct,
        total_hours=round(total_hours, 1),
        remaining_hours=round(remaining_hours, 1),
        completed_hours=round(completed_hours, 1),
        on_track=on_track,
        on_track_reason=reason,
        at_risk=_dedupe(at_risk),
        aging=aging,
    )


def _dedupe(tickets: Iterable[TicketRef]) -> list[TicketRef]:
    seen: set[int] = set()
    out: list[TicketRef] = []
    for t in tickets:
        if t.id not in seen:
            seen.add(t.id)
            out.append(t)
    return out


# ---------------------------------------------------------------------------
# 2. Team workload & capacity
# ---------------------------------------------------------------------------
def get_team_workload(
    project: str | None = None,
    team: str | None = None,
    iteration_name: str | None = None,
) -> TeamWorkload:
    project = _resolve_project(project)
    team = _resolve_team(team)
    iteration = _resolve_iteration(project, team, iteration_name)
    if not iteration:
        return TeamWorkload(project=project, team=team)

    iter_name = iteration.get("name", "") or ""
    iter_path = iteration.get("path", "") or iter_name
    iter_id = iteration.get("id", "") or ""
    start, end = _iteration_dates(iteration)
    working_days = _working_days(start, end)

    tickets = [
        t for t in _fetch_iteration_items(project, iter_path)
        if _state_bucket(t.state) != "removed"
    ]

    # Capacity: hours/day per member * working days (minus team days off).
    days_off = ado_rest.get_team_days_off(project, team, iter_id) if iter_id else []
    days_off_count = 0
    for span in days_off:
        s = _parse_dt(span.get("start"))
        f = _parse_dt(span.get("end"))
        days_off_count += _working_days(s.date() if s else None, f.date() if f else None)
    effective_days = max(working_days - days_off_count, 0)

    capacity_by_name: dict[str, float] = {}
    if iter_id:
        for cap in ado_rest.get_team_capacity(project, team, iter_id):
            member = cap.get("teamMember") or {}
            name = member.get("displayName") or member.get("uniqueName") or ""
            per_day = sum(
                _as_float(a.get("capacityPerDay")) for a in cap.get("activities", []) or []
            )
            if name:
                capacity_by_name[name] = per_day * effective_days

    loads: dict[str, AssigneeLoad] = {}
    unassigned: list[TicketRef] = []
    for t in tickets:
        if t.assigned_to == "Unassigned":
            unassigned.append(t)
            continue
        load = loads.get(t.assigned_to)
        if not load:
            load = AssigneeLoad(
                assignee=t.assigned_to,
                capacity_hours=round(capacity_by_name.get(t.assigned_to, 0.0), 1),
            )
            loads[t.assigned_to] = load
        load.item_count += 1
        bucket = _state_bucket(t.state)
        if bucket == "done":
            load.completed_count += 1
        elif bucket == "active":
            load.active_count += 1
            load.remaining_hours += t.remaining_hours
        else:
            load.remaining_hours += t.remaining_hours

    for load in loads.values():
        load.remaining_hours = round(load.remaining_hours, 1)
        if load.capacity_hours > 0:
            load.utilization_pct = round(100.0 * load.remaining_hours / load.capacity_hours, 1)
            if load.utilization_pct > 100:
                load.status = "overloaded"
            elif load.utilization_pct < 50:
                load.status = "underutilized"
            else:
                load.status = "balanced"
        else:
            load.utilization_pct = None
            load.status = "unknown"

    ranked = sorted(
        loads.values(),
        key=lambda l: (l.utilization_pct if l.utilization_pct is not None else -1, l.item_count),
        reverse=True,
    )
    return TeamWorkload(
        project=project,
        team=team,
        iteration_name=iter_name,
        assignments=ranked,
        unassigned=unassigned,
        unassigned_count=len(unassigned),
    )


# ---------------------------------------------------------------------------
# 4. Blockers & dependencies
# ---------------------------------------------------------------------------
def get_blockers(
    project: str | None = None,
    team: str | None = None,
    iteration_name: str | None = None,
) -> BlockerReport:
    project = _resolve_project(project)
    team = _resolve_team(team)
    iteration = _resolve_iteration(project, team, iteration_name)
    if not iteration:
        return BlockerReport(project=project, team=team)

    iter_name = iteration.get("name", "") or ""
    iter_path = iteration.get("path", "") or iter_name
    tickets = [
        t for t in _fetch_iteration_items(project, iter_path)
        if _state_bucket(t.state) != "removed"
    ]

    # Only unfinished items can be blockers. Batch-fetch their link relations in
    # a single call (instead of one REST call per item) for performance.
    candidates = [t for t in tickets if _state_bucket(t.state) != "done"]
    rel_by_id: dict[int, list[dict[str, Any]]] = {}
    if candidates:
        for raw in ado_rest.get_work_items_relations_batch([t.id for t in candidates]):
            rid = int(raw.get("id") or 0)
            rel_by_id[rid] = raw.get("relations", []) or []

    # Collect all dependency target ids and resolve them in one batch.
    dep_targets: set[int] = set()
    for rels in rel_by_id.values():
        for rel in rels:
            if rel.get("rel") == "System.LinkTypes.Dependency-Reverse":
                tid = _rel_target_id(rel)
                if tid:
                    dep_targets.add(tid)
    dep_lookup: dict[int, TicketRef] = {}
    if dep_targets:
        for wi in ado_rest.get_work_items_batch(list(dep_targets)):
            tk = _to_ticket(project, wi)
            dep_lookup[tk.id] = tk

    blockers: list[BlockerInfo] = []
    unresolved_deps: list[TicketRef] = []
    for t in candidates:
        blocked_by: list[TicketRef] = []
        reason_parts: list[str] = []
        if (t.state or "").lower() == _BLOCKED_STATE:
            reason_parts.append("State is Blocked")
        tag_hits = [
            tag for tag in t.tags
            if any(h in tag.lower() for h in _BLOCKED_TAG_HINTS)
        ]
        if tag_hits:
            reason_parts.append(f"Tagged '{', '.join(tag_hits)}'")

        # Predecessor / blocked-by dependencies that are not yet resolved.
        for rel in rel_by_id.get(t.id, []):
            if rel.get("rel") == "System.LinkTypes.Dependency-Reverse":
                tid = _rel_target_id(rel)
                dep = dep_lookup.get(tid) if tid else None
                if dep and _state_bucket(dep.state) not in ("done", "removed"):
                    blocked_by.append(dep)
                    unresolved_deps.append(dep)

        if reason_parts or blocked_by:
            if blocked_by and not reason_parts:
                reason_parts.append(
                    f"Waiting on {len(blocked_by)} unresolved dependency(ies)"
                )
            blockers.append(
                BlockerInfo(
                    ticket=t,
                    reason="; ".join(reason_parts),
                    owner=t.assigned_to,
                    blocked_by=blocked_by,
                )
            )

    return BlockerReport(
        project=project,
        team=team,
        iteration_name=iter_name,
        count=len(blockers),
        blockers=blockers,
        unresolved_dependencies=_dedupe(unresolved_deps),
    )


def _rel_target_id(rel: dict[str, Any]) -> int | None:
    url = rel.get("url", "") or ""
    try:
        return int(url.rstrip("/").rsplit("/", 1)[-1])
    except (ValueError, IndexError):
        return None


def _link_target_ticket(project: str, rel: dict[str, Any]) -> TicketRef | None:
    target_id = _rel_target_id(rel)
    if target_id is None:
        return None
    items = ado_rest.get_work_items_batch([target_id])
    return _to_ticket(project, items[0]) if items else None


# ---------------------------------------------------------------------------
# 3. Work-item intelligence (lookup / detail)
# ---------------------------------------------------------------------------
def get_work_item_detail(
    work_item_id: int, project: str | None = None
) -> WorkItemDetail:
    project = _resolve_project(project)
    raw = ado_rest.get_work_item_with_relations(work_item_id)
    if not raw:
        raise ValueError(f"Work item {work_item_id} not found.")
    ticket = _to_ticket(project, raw)
    fields = raw.get("fields", {})
    description = (
        fields.get("System.Description")
        or fields.get("Microsoft.VSTS.TCM.ReproSteps")
        or ""
    )

    parent: TicketRef | None = None
    children: list[TicketRef] = []
    related: list[TicketRef] = []
    linked_bugs: list[TicketRef] = []
    for rel in raw.get("relations", []) or []:
        rel_type = rel.get("rel", "")
        if "Hierarchy-Reverse" in rel_type:
            parent = _link_target_ticket(project, rel)
        elif "Hierarchy-Forward" in rel_type:
            child = _link_target_ticket(project, rel)
            if child:
                children.append(child)
        elif "Related" in rel_type or "Dependency" in rel_type:
            other = _link_target_ticket(project, rel)
            if other:
                related.append(other)
                if other.type.lower() == "bug":
                    linked_bugs.append(other)

    comments = [
        WorkItemComment(
            author=_person_name(c.get("createdBy")),
            text=_strip_html(c.get("text", "")),
            created_date=c.get("createdDate"),
        )
        for c in ado_rest.get_work_item_comments(work_item_id, project)
    ]

    history: list[WorkItemHistoryEntry] = []
    for upd in ado_rest.get_work_item_updates(work_item_id):
        changed_fields = upd.get("fields") or {}
        author = _person_name((upd.get("revisedBy") or {}))
        changed_date = (upd.get("fields", {}).get("System.ChangedDate", {}) or {}).get("newValue")
        for fname, change in changed_fields.items():
            if fname in ("System.Rev", "System.AuthorizedDate", "System.RevisedDate",
                         "System.ChangedDate", "System.Watermark"):
                continue
            history.append(
                WorkItemHistoryEntry(
                    author=author,
                    changed_date=changed_date,
                    field=fname.split(".")[-1],
                    old_value=_short(change.get("oldValue")),
                    new_value=_short(change.get("newValue")),
                )
            )

    return WorkItemDetail(
        ticket=ticket,
        description=_strip_html(description),
        parent=parent,
        children=children,
        related=related,
        linked_bugs=linked_bugs,
        comments=comments,
        history=history[-25:],
    )


def _strip_html(text: Any) -> str:
    if not text or not isinstance(text, str):
        return ""
    import re

    cleaned = re.sub(r"<[^>]+>", " ", text)
    cleaned = cleaned.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    return " ".join(cleaned.split())


def _short(value: Any, limit: int = 80) -> str:
    s = _person_name(value) if isinstance(value, dict) else str(value if value is not None else "")
    return s if len(s) <= limit else s[: limit - 1] + "…"


# ---------------------------------------------------------------------------
# 6. Search & reporting
# ---------------------------------------------------------------------------
def search_work_items(
    project: str | None = None,
    text: str | None = None,
    *,
    iteration_name: str | None = None,
    assignee: str | None = None,
    state: str | None = None,
    priority: int | None = None,
    work_item_type: str | None = None,
    area_path: str | None = None,
    tag: str | None = None,
    top: int = 50,
) -> SearchResults:
    project = _resolve_project(project)

    def esc(v: str) -> str:
        return v.replace("'", "''")

    clauses = [f"[System.TeamProject] = '{esc(project)}'"]
    if text:
        clauses.append(f"[System.Title] CONTAINS '{esc(text)}'")
    if iteration_name:
        clauses.append(f"[System.IterationPath] UNDER '{esc(iteration_name)}'")
    if assignee:
        clauses.append(f"[System.AssignedTo] CONTAINS '{esc(assignee)}'")
    if state:
        clauses.append(f"[System.State] = '{esc(state)}'")
    if priority is not None:
        clauses.append(f"[Microsoft.VSTS.Common.Priority] = {int(priority)}")
    if work_item_type:
        clauses.append(f"[System.WorkItemType] = '{esc(work_item_type)}'")
    if area_path:
        clauses.append(f"[System.AreaPath] UNDER '{esc(area_path)}'")
    if tag:
        clauses.append(f"[System.Tags] CONTAINS '{esc(tag)}'")

    wiql = (
        "SELECT [System.Id] FROM WorkItems WHERE "
        + " AND ".join(clauses)
        + " ORDER BY [System.ChangedDate] DESC"
    )
    ids = ado_rest.run_wiql(project, wiql)[: max(1, top)]
    items = ado_rest.get_work_items_batch(ids)
    results = [_to_ticket(project, wi) for wi in items]
    return SearchResults(project=project, count=len(results), results=results, wiql=wiql)


# ---------------------------------------------------------------------------
# 5. Velocity
# ---------------------------------------------------------------------------
def get_velocity(
    project: str | None = None,
    team: str | None = None,
    history_count: int = 5,
) -> VelocityInfo:
    project = _resolve_project(project)
    team = _resolve_team(team)
    iterations = ado_rest.list_team_iterations(project, team)
    today = date.today()

    def completed_points(path: str) -> IterationVelocity:
        safe = path.replace("'", "''")
        wiql = (
            "SELECT [System.Id] FROM WorkItems WHERE "
            f"[System.TeamProject] = '{project.replace(chr(39), chr(39) * 2)}' "
            f"AND [System.IterationPath] UNDER '{safe}' "
            "AND [System.WorkItemType] IN ('User Story', 'Product Backlog Item', 'Feature', 'Bug') "
            "AND [System.State] IN ('Done', 'Closed', 'Completed', 'Resolved')"
        )
        ids = ado_rest.run_wiql(project, wiql)
        items = ado_rest.get_work_items_batch(
            ids, fields=["System.Id", "Microsoft.VSTS.Scheduling.StoryPoints"]
        )
        pts = sum(
            _as_float(i.get("fields", {}).get("Microsoft.VSTS.Scheduling.StoryPoints"))
            for i in items
        )
        return IterationVelocity(iteration_name="", completed_points=round(pts, 1), completed_items=len(items))

    history: list[IterationVelocity] = []
    current: IterationVelocity | None = None
    for it in iterations:
        _, finish = _iteration_dates(it)
        path = it.get("path") or it.get("name") or ""
        name = it.get("name") or path
        if finish and finish < today:
            v = completed_points(path)
            v.iteration_name = name
            history.append(v)
        elif finish and finish >= today and current is None:
            v = completed_points(path)
            v.iteration_name = name
            current = v

    history = history[-history_count:]
    avg = round(sum(v.completed_points for v in history) / len(history), 1) if history else 0.0

    trend = "unknown"
    if len(history) >= 2:
        last, prev = history[-1].completed_points, history[-2].completed_points
        if last > prev * 1.1:
            trend = "up"
        elif last < prev * 0.9:
            trend = "down"
        else:
            trend = "flat"

    return VelocityInfo(
        project=project,
        team=team,
        current=current,
        history=history,
        average_points=avg,
        trend=trend,
    )


# ---------------------------------------------------------------------------
# Reporting — compose markdown reports from the deterministic data above.
# ---------------------------------------------------------------------------
def _ticket_line(t: TicketRef) -> str:
    prio = f"P{t.priority}" if t.priority is not None else "P-"
    return (
        f"- [AB#{t.id}]({t.url}) — {t.title} "
        f"· _{t.assigned_to}_ · {t.state} · {prio}"
    )


def build_report(
    kind: str,
    project: str | None = None,
    team: str | None = None,
    iteration_name: str | None = None,
) -> str:
    kind = (kind or "sprint_health").strip().lower().replace(" ", "_")
    if kind in ("sprint_health", "health", "sprint"):
        return _sprint_health_report(project, team, iteration_name)
    if kind in ("blocker", "blockers"):
        return _blocker_report(project, team, iteration_name)
    if kind in ("workload", "capacity"):
        return _workload_report(project, team, iteration_name)
    raise ValueError(f"Unknown report kind: {kind}")


def _sprint_health_report(project, team, iteration_name) -> str:
    h = get_sprint_health(project, team, iteration_name)
    verdict = "On track" if h.on_track else ("At risk" if h.on_track is False else "Unknown")
    lines = [
        f"# Sprint Health — {h.iteration_name or 'Current Sprint'}",
        f"**Team:** {h.team}  |  **Window:** {h.start_date or '?'} → {h.end_date or '?'}  "
        f"|  **Working days left:** {h.days_remaining}",
        "",
        "## Progress",
        f"- **Completion:** {h.completion_pct}% ({h.completed_items}/{h.total_items} items done)",
        f"- **In progress:** {h.active_items}  |  **Not started:** {h.open_items}  "
        f"|  **Blocked:** {h.blocked_items}",
        f"- **Remaining work:** {h.remaining_hours}h of {h.total_hours}h",
        f"- **Verdict:** {verdict} — {h.on_track_reason}",
    ]
    if h.at_risk:
        lines += ["", "## At-risk items"] + [_ticket_line(t) for t in h.at_risk]
    if h.aging:
        lines += ["", f"## Aging / stuck (no update in {get_settings().sprint_aging_days}+ days)"]
        lines += [_ticket_line(t) for t in h.aging]
    return "\n".join(lines)


def _blocker_report(project, team, iteration_name) -> str:
    r = get_blockers(project, team, iteration_name)
    lines = [
        f"# Blocker Report — {r.iteration_name or 'Current Sprint'}",
        f"**Team:** {r.team}  |  **Blocked items:** {r.count}",
        "",
    ]
    if not r.blockers:
        lines.append("No blockers detected. 🎉")
    for b in r.blockers:
        lines.append(_ticket_line(b.ticket) + f"  \n  ↳ _{b.reason}_ (owner: {b.owner})")
        for dep in b.blocked_by:
            lines.append(f"    - blocked by [AB#{dep.id}]({dep.url}) — {dep.title} ({dep.state})")
    if r.unresolved_dependencies:
        lines += ["", "## Unresolved dependencies"]
        lines += [_ticket_line(t) for t in r.unresolved_dependencies]
    return "\n".join(lines)


def _workload_report(project, team, iteration_name) -> str:
    w = get_team_workload(project, team, iteration_name)
    lines = [
        f"# Workload Report — {w.iteration_name or 'Current Sprint'}",
        f"**Team:** {w.team}  |  **Unassigned items:** {w.unassigned_count}",
        "",
        "| Assignee | Items | Active | Remaining h | Capacity h | Utilisation | Status |",
        "|---|---|---|---|---|---|---|",
    ]
    for a in w.assignments:
        util = f"{a.utilization_pct}%" if a.utilization_pct is not None else "—"
        cap = f"{a.capacity_hours}" if a.capacity_hours else "—"
        lines.append(
            f"| {a.assignee} | {a.item_count} | {a.active_count} | "
            f"{a.remaining_hours} | {cap} | {util} | {a.status} |"
        )
    if w.unassigned:
        lines += ["", "## Unassigned"] + [_ticket_line(t) for t in w.unassigned]
    return "\n".join(lines)
