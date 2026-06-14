"""Pydantic models for SprintForge Scrum-Master insights.

These are the deterministic shapes returned by ``sprint_analytics_service`` —
the single source of truth for sprint health, workload, blockers, work-item
detail, search and velocity. The assistant agent calls the service (via tools)
and never invents these numbers itself.
"""
from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class TicketRef(BaseModel):
    """A compact, link-carrying reference to a single work item.

    Every ticket the assistant surfaces is built from this shape so the strict
    "link + owner + status + priority + sprint" format can always be rendered.
    """

    id: int
    title: str = ""
    type: str = ""
    state: str = ""
    assigned_to: str = "Unassigned"
    priority: Optional[int] = None
    iteration: str = ""
    area_path: str = ""
    tags: List[str] = Field(default_factory=list)
    remaining_hours: float = 0.0
    story_points: Optional[float] = None
    changed_date: Optional[str] = None
    url: str = ""


class SprintHealth(BaseModel):
    project: str
    team: str
    iteration_name: str = ""
    iteration_path: str = ""
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    days_total: int = 0
    days_remaining: int = 0
    total_items: int = 0
    open_items: int = 0
    active_items: int = 0
    completed_items: int = 0
    blocked_items: int = 0
    completion_pct: float = 0.0
    total_hours: float = 0.0
    remaining_hours: float = 0.0
    completed_hours: float = 0.0
    on_track: Optional[bool] = None
    on_track_reason: str = ""
    at_risk: List[TicketRef] = Field(default_factory=list)
    aging: List[TicketRef] = Field(default_factory=list)


class AssigneeLoad(BaseModel):
    assignee: str
    item_count: int = 0
    active_count: int = 0
    completed_count: int = 0
    remaining_hours: float = 0.0
    capacity_hours: float = 0.0
    utilization_pct: Optional[float] = None
    status: str = "unknown"  # overloaded | balanced | underutilized | unknown


class TeamWorkload(BaseModel):
    project: str
    team: str
    iteration_name: str = ""
    assignments: List[AssigneeLoad] = Field(default_factory=list)
    unassigned: List[TicketRef] = Field(default_factory=list)
    unassigned_count: int = 0


class BlockerInfo(BaseModel):
    ticket: TicketRef
    reason: str = ""
    owner: str = "Unassigned"
    blocked_by: List[TicketRef] = Field(default_factory=list)


class BlockerReport(BaseModel):
    project: str
    team: str
    iteration_name: str = ""
    count: int = 0
    blockers: List[BlockerInfo] = Field(default_factory=list)
    unresolved_dependencies: List[TicketRef] = Field(default_factory=list)


class WorkItemComment(BaseModel):
    author: str = ""
    text: str = ""
    created_date: Optional[str] = None


class WorkItemHistoryEntry(BaseModel):
    author: str = ""
    changed_date: Optional[str] = None
    field: str = ""
    old_value: str = ""
    new_value: str = ""


class WorkItemDetail(BaseModel):
    ticket: TicketRef
    description: str = ""
    parent: Optional[TicketRef] = None
    children: List[TicketRef] = Field(default_factory=list)
    related: List[TicketRef] = Field(default_factory=list)
    linked_bugs: List[TicketRef] = Field(default_factory=list)
    comments: List[WorkItemComment] = Field(default_factory=list)
    history: List[WorkItemHistoryEntry] = Field(default_factory=list)


class SearchResults(BaseModel):
    project: str
    count: int = 0
    results: List[TicketRef] = Field(default_factory=list)
    wiql: str = ""


class IterationVelocity(BaseModel):
    iteration_name: str
    completed_points: float = 0.0
    completed_items: int = 0


class VelocityInfo(BaseModel):
    project: str
    team: str
    current: Optional[IterationVelocity] = None
    history: List[IterationVelocity] = Field(default_factory=list)
    average_points: float = 0.0
    trend: str = ""  # up | down | flat | unknown
