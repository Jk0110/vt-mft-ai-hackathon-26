from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from app.models.common import ChatTurn


class KPI(BaseModel):
    label: str
    value: float | int | str
    unit: Optional[str] = None
    trend: Optional[float] = None  # +/- percent vs previous period
    status: Optional[str] = None   # green/amber/red
    hint: Optional[str] = None     # short helper text shown below the value
    icon: Optional[str] = None     # lucide icon name resolved on the FE


class BurndownPoint(BaseModel):
    day: str
    remaining: float
    ideal: float


class WorkflowBucket(BaseModel):
    state: str
    count: int


class RiskItem(BaseModel):
    id: str
    title: str
    severity: str
    owner: Optional[str] = None
    type: Optional[str] = None
    state: Optional[str] = None


class SprintSnapshot(BaseModel):
    """High-level snapshot of the in-flight iteration."""
    name: Optional[str] = None
    path: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    days_remaining: Optional[int] = None
    progress_pct: float = 0.0
    planned_items: int = 0
    completed_items: int = 0
    in_progress_items: int = 0
    blocked_items: int = 0
    at_risk: bool = False
    health: str = "green"
    summary: Optional[str] = None


class VelocityPoint(BaseModel):
    sprint: str
    planned: int
    completed: int


class BuildPoint(BaseModel):
    date: str
    succeeded: int
    failed: int


class BuildHealth(BaseModel):
    total: int = 0
    succeeded: int = 0
    failed: int = 0
    running: int = 0
    success_rate_pct: float = 0.0
    last_24h: int = 0
    avg_duration_min: Optional[float] = None
    trend: List[BuildPoint] = Field(default_factory=list)


class TeamMember(BaseModel):
    display_name: str
    active_items: int = 0
    completed_items: int = 0
    bugs: int = 0
    hours_remaining: float = 0.0
    hours_completed: float = 0.0
    capacity_hours: float = 0.0
    utilization_pct: float = 0.0


class Milestone(BaseModel):
    id: str
    title: str
    type: str
    state: str
    owner: Optional[str] = None
    due_date: Optional[str] = None
    progress_pct: float = 0.0
    children_total: int = 0
    children_done: int = 0


class MilestoneSummary(BaseModel):
    delivered: List[Milestone] = Field(default_factory=list)
    upcoming: List[Milestone] = Field(default_factory=list)
    in_flight: List[Milestone] = Field(default_factory=list)


class BillingSummary(BaseModel):
    total_estimated_hours: float = 0.0
    completed_hours: float = 0.0
    remaining_hours: float = 0.0
    capacity_hours: float = 0.0
    burn_pct: float = 0.0
    over_budget: bool = False
    sprint_estimated_hours: float = 0.0
    sprint_completed_hours: float = 0.0


class BacklogSummary(BaseModel):
    total: int = 0
    by_type: Dict[str, int] = Field(default_factory=dict)
    unassigned: int = 0
    high_priority: int = 0


class UpcomingItem(BaseModel):
    id: str
    title: str
    type: str
    state: str
    owner: Optional[str] = None
    iteration: Optional[str] = None
    priority: Optional[int] = None
    estimate_hours: Optional[float] = None


class ExecutiveDashboard(BaseModel):
    project: str
    generated_at: Optional[str] = None
    kpis: List[KPI] = Field(default_factory=list)
    sprint: SprintSnapshot = Field(default_factory=SprintSnapshot)
    burndown: List[BurndownPoint] = Field(default_factory=list)
    workflow: List[WorkflowBucket] = Field(default_factory=list)
    velocity: List[VelocityPoint] = Field(default_factory=list)
    builds: BuildHealth = Field(default_factory=BuildHealth)
    risks: List[RiskItem] = Field(default_factory=list)
    milestones: MilestoneSummary = Field(default_factory=MilestoneSummary)
    team: List[TeamMember] = Field(default_factory=list)
    billing: BillingSummary = Field(default_factory=BillingSummary)
    backlog: BacklogSummary = Field(default_factory=BacklogSummary)
    upcoming: List[UpcomingItem] = Field(default_factory=list)
    recent_builds: List[dict] = Field(default_factory=list)


class ExecChatRequest(BaseModel):
    project: str
    message: str
    history: List[ChatTurn] = Field(default_factory=list)


class ExecChatResponse(BaseModel):
    answer: str
    citations: List[str] = Field(default_factory=list)
