"""Unit tests for the deterministic sprint analytics math.

These mock the Azure DevOps REST layer so the computation (state bucketing,
completion %, blocked detection, workload, working-day counting) is verified in
isolation without hitting the network.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.services import sprint_analytics_service as a


def _wi(
    wid: int,
    *,
    title: str = "Item",
    wtype: str = "Task",
    state: str = "New",
    assigned: str | None = None,
    priority: int | None = None,
    remaining: float = 0.0,
    tags: str = "",
    changed: str | None = None,
    story_points: float | None = None,
) -> dict:
    fields = {
        "System.Id": wid,
        "System.Title": title,
        "System.WorkItemType": wtype,
        "System.State": state,
        "System.IterationPath": "Proj\\Sprint 1",
        "Microsoft.VSTS.Scheduling.RemainingWork": remaining,
        "System.Tags": tags,
    }
    if assigned is not None:
        fields["System.AssignedTo"] = {"displayName": assigned}
    if priority is not None:
        fields["Microsoft.VSTS.Common.Priority"] = priority
    if changed is not None:
        fields["System.ChangedDate"] = changed
    if story_points is not None:
        fields["Microsoft.VSTS.Scheduling.StoryPoints"] = story_points
    return {"id": wid, "fields": fields}


def test_state_bucket():
    assert a._state_bucket("Done") == "done"
    assert a._state_bucket("Closed") == "done"
    assert a._state_bucket("Active") == "active"
    assert a._state_bucket("In Progress") == "active"
    assert a._state_bucket("Blocked") == "active"
    assert a._state_bucket("New") == "open"
    assert a._state_bucket("To Do") == "open"
    assert a._state_bucket("Removed") == "removed"


def test_is_blocked_by_state_and_tag():
    blocked_state = a._to_ticket("P", _wi(1, state="Blocked"))
    blocked_tag = a._to_ticket("P", _wi(2, tags="blocked; ui"))
    impediment = a._to_ticket("P", _wi(3, tags="impediment"))
    normal = a._to_ticket("P", _wi(4, state="Active", tags="ui"))
    assert a._is_blocked(blocked_state)
    assert a._is_blocked(blocked_tag)
    assert a._is_blocked(impediment)
    assert not a._is_blocked(normal)


def test_working_days():
    # Mon 2024-01-01 .. Sun 2024-01-07 -> 5 working days
    assert a._working_days(date(2024, 1, 1), date(2024, 1, 7)) == 5
    assert a._working_days(date(2024, 1, 1), date(2024, 1, 1)) == 1  # a Monday
    assert a._working_days(None, None) == 0
    assert a._working_days(date(2024, 1, 7), date(2024, 1, 1)) == 0  # end before start


def test_work_item_url():
    t = a._to_ticket("MyProj", _wi(42))
    assert t.url.endswith("/MyProj/_workitems/edit/42")


def test_sprint_health_counts(monkeypatch):
    today = date.today()
    recent = (today - timedelta(days=0)).isoformat() + "T00:00:00Z"
    old = (today - timedelta(days=30)).isoformat() + "T00:00:00Z"
    items = [
        _wi(1, state="Done", remaining=0, changed=recent),
        _wi(2, state="Done", remaining=0, changed=recent),
        _wi(3, state="Active", remaining=5, changed=recent),
        _wi(4, state="New", remaining=8, changed=old),  # aging
        _wi(5, state="Blocked", remaining=3, tags="blocked", changed=recent),
        _wi(6, state="Removed", remaining=99, changed=recent),  # excluded
    ]
    iteration = {
        "name": "Sprint 1",
        "path": "Proj\\Sprint 1",
        "attributes": {
            "startDate": (today - timedelta(days=2)).isoformat() + "T00:00:00Z",
            "finishDate": (today + timedelta(days=5)).isoformat() + "T00:00:00Z",
        },
    }
    monkeypatch.setattr(a, "_resolve_iteration", lambda p, t, i: iteration)
    monkeypatch.setattr(a.ado_rest, "run_wiql", lambda p, w: [1, 2, 3, 4, 5, 6])
    monkeypatch.setattr(a.ado_rest, "get_work_items_batch", lambda ids, fields=None: items)

    h = a.get_sprint_health("Proj", "Team")
    assert h.total_items == 5  # Removed excluded
    assert h.completed_items == 2
    assert h.active_items == 2  # Active + Blocked
    assert h.open_items == 1
    assert h.blocked_items == 1
    assert h.completion_pct == 40.0  # 2 / 5
    assert any(t.id == 4 for t in h.aging)  # the 30-day-old item


def test_team_workload(monkeypatch):
    items = [
        _wi(1, state="Active", assigned="Alice", remaining=10),
        _wi(2, state="New", assigned="Alice", remaining=6),
        _wi(3, state="Done", assigned="Bob", remaining=0),
        _wi(4, state="New", assigned=None, remaining=4),  # unassigned
    ]
    iteration = {"name": "Sprint 1", "path": "Proj\\Sprint 1", "id": "it1", "attributes": {}}
    monkeypatch.setattr(a, "_resolve_iteration", lambda p, t, i: iteration)
    monkeypatch.setattr(a.ado_rest, "run_wiql", lambda p, w: [1, 2, 3, 4])
    monkeypatch.setattr(a.ado_rest, "get_work_items_batch", lambda ids, fields=None: items)
    monkeypatch.setattr(a.ado_rest, "get_team_days_off", lambda p, t, i: [])
    monkeypatch.setattr(a.ado_rest, "get_team_capacity", lambda p, t, i: [])

    w = a.get_team_workload("Proj", "Team")
    assert w.unassigned_count == 1
    alice = next(x for x in w.assignments if x.assignee == "Alice")
    assert alice.item_count == 2
    assert alice.remaining_hours == 16.0
    assert alice.status == "unknown"  # no capacity configured


def test_search_builds_wiql(monkeypatch):
    captured = {}

    def fake_wiql(project, wiql):
        captured["wiql"] = wiql
        return [1]

    monkeypatch.setattr(a.ado_rest, "run_wiql", fake_wiql)
    monkeypatch.setattr(
        a.ado_rest, "get_work_items_batch", lambda ids, fields=None: [_wi(1, title="Login bug", wtype="Bug")]
    )
    res = a.search_work_items("Proj", "login", state="Active", priority=1, tag="security")
    assert res.count == 1
    assert "[System.Title] CONTAINS 'login'" in captured["wiql"]
    assert "[System.State] = 'Active'" in captured["wiql"]
    assert "[Microsoft.VSTS.Common.Priority] = 1" in captured["wiql"]
    assert "[System.Tags] CONTAINS 'security'" in captured["wiql"]


def test_resolve_project_requires_value(monkeypatch):
    monkeypatch.setattr(a, "get_settings", lambda: type("S", (), {"ado_default_project": ""})())
    with pytest.raises(ValueError):
        a._resolve_project(None)
