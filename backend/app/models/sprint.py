from __future__ import annotations

from datetime import date
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

WorkItemType = Literal["Epic", "Feature", "User Story", "Task", "Bug"]


class Developer(BaseModel):
    id: str
    display_name: str
    email: str
    skills: List[str] = Field(default_factory=list)
    available_hours: float = 0.0


class SprintPlanRequest(BaseModel):
    project: str
    team: str
    iteration_id: Optional[str] = None
    iteration_name: Optional[str] = None
    sprint_length_days: int = 10
    feature_description: str
    target_team_members: List[str] = Field(default_factory=list)
    # Optional manager-confirmed developer roster + capacities. When
    # supplied we skip the ADO lookup and use this list verbatim.
    developers: Optional[List["Developer"]] = None


class TeamRosterRequest(BaseModel):
    """Used to fetch the team roster + suggested capacities for confirmation."""

    project: str
    team: str
    sprint_length_days: int = 10


class TeamRosterResponse(BaseModel):
    developers: List["Developer"]
    notes: List[str] = Field(default_factory=list)


class IterationOption(BaseModel):
    id: str
    name: str
    path: str


class WorkItemDraft(BaseModel):
    """A proposed work item the manager can edit before publishing."""

    temp_id: str
    type: WorkItemType
    title: str
    description: str
    parent_temp_id: Optional[str] = None
    assigned_to: Optional[str] = None
    estimate_hours: float = 0.0
    priority: int = 2  # 1 highest .. 4 lowest
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    tags: List[str] = Field(default_factory=list)


class SprintPlan(BaseModel):
    plan_id: str
    project: str
    team: str
    iteration_id: Optional[str] = None
    iteration_name: Optional[str] = None
    sprint_length_days: int
    developers: List[Developer]
    work_items: List[WorkItemDraft]
    summary: str


class PublishSprintRequest(BaseModel):
    plan: SprintPlan
    create_in_azure_devops: bool = True


class PublishedWorkItem(BaseModel):
    temp_id: str
    azure_devops_id: int
    url: str


class FailedWorkItem(BaseModel):
    temp_id: str
    type: str
    title: str
    error: str


class PublishSprintResponse(BaseModel):
    plan_id: str
    created: List[PublishedWorkItem]
    failed: List[FailedWorkItem] = []


class CalendarEvent(BaseModel):
    title: str
    start: date
    end: date
    assignee: Optional[str] = None
    work_item_temp_id: Optional[str] = None
    color: Optional[str] = None
    estimate_hours: float = 0.0
    work_item_type: Optional[WorkItemType] = None
    parent_title: Optional[str] = None


# Resolve forward refs (SprintPlanRequest references Developer)
SprintPlanRequest.model_rebuild()
TeamRosterResponse.model_rebuild()

