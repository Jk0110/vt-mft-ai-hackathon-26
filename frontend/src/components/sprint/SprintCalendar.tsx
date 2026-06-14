import { useMemo, useState } from 'react';
import FullCalendar from '@fullcalendar/react';
import dayGridPlugin from '@fullcalendar/daygrid';
import timeGridPlugin from '@fullcalendar/timegrid';
import interactionPlugin from '@fullcalendar/interaction';
import type { EventClickArg } from '@fullcalendar/core';
import { X } from 'lucide-react';
import type { CalendarEvent, SprintPlan, WorkItemDraft } from '@/types';

interface Props {
  events: CalendarEvent[];
  plan: SprintPlan;
  onChangePlan?: (plan: SprintPlan) => void;
}

/**
 * Color-coded sprint calendar. Each developer gets a distinct colour
 * (derived from the backend `color` field). Clicking an event opens an
 * inline drawer where the manager can edit hours, assignee, and title
 * before publishing the plan to Azure DevOps.
 */
export default function SprintCalendar({ events, plan, onChangePlan }: Props) {
  const [selectedTempId, setSelectedTempId] = useState<string | null>(null);

  // Build a legend mapping assignee -> color (in event order so colours
  // match what FullCalendar paints).
  const legend = useMemo(() => {
    const seen = new Map<string, string>();
    for (const e of events) {
      const key = e.assignee ?? 'Unassigned';
      if (!seen.has(key) && e.color) {
        seen.set(key, e.color);
      }
    }
    return Array.from(seen.entries()).map(([name, color]) => ({ name, color }));
  }, [events]);

  const fcEvents = events.map((e, i) => ({
    id: e.work_item_temp_id || String(i),
    title: `${e.title} · ${e.estimate_hours}h`,
    start: e.start,
    end: e.end,
    backgroundColor: e.color ?? '#0078d4',
    borderColor: e.color ?? '#0078d4',
    textColor: '#ffffff',
    extendedProps: {
      assignee: e.assignee,
      tempId: e.work_item_temp_id,
      parentTitle: e.parent_title,
      hours: e.estimate_hours,
      type: e.work_item_type,
    },
  }));

  const onEventClick = (arg: EventClickArg) => {
    const tempId = (arg.event.extendedProps as { tempId?: string }).tempId;
    if (tempId) setSelectedTempId(tempId);
  };

  const selected =
    selectedTempId != null
      ? plan.work_items.find((w) => w.temp_id === selectedTempId) ?? null
      : null;

  const updateSelected = (patch: Partial<WorkItemDraft>) => {
    if (!selected || !onChangePlan) return;
    const nextItems = plan.work_items.map((w) =>
      w.temp_id === selected.temp_id ? { ...w, ...patch } : w,
    );
    onChangePlan({ ...plan, work_items: nextItems });
  };

  return (
    <div className="sprint-calendar-wrap">
      {legend.length > 0 && (
        <div className="sprint-calendar-legend">
          {legend.map(({ name, color }) => (
            <div key={name} className="legend-item">
              <span
                className="legend-swatch"
                style={{ background: color }}
              />
              <span className="legend-label">{name}</span>
            </div>
          ))}
        </div>
      )}

      <div className="sprint-calendar-grid">
        <FullCalendar
          plugins={[dayGridPlugin, timeGridPlugin, interactionPlugin]}
          initialView="dayGridMonth"
          height={620}
          headerToolbar={{
            left: 'prev,next today',
            center: 'title',
            right: 'dayGridMonth,timeGridWeek',
          }}
          events={fcEvents}
          eventClick={onEventClick}
          eventDisplay="block"
          dayMaxEvents={3}
        />

        {selected && onChangePlan && (
          <aside className="event-drawer">
            <div className="event-drawer-header">
              <div>
                <div className="event-drawer-eyebrow">
                  {selected.type} · {selected.temp_id}
                </div>
                <h3>Edit work item</h3>
              </div>
              <button
                className="btn btn-ghost"
                onClick={() => setSelectedTempId(null)}
                title="Close"
              >
                <X size={14} />
              </button>
            </div>

            <div className="field">
              <label>Title</label>
              <input
                className="input"
                value={selected.title}
                onChange={(e) => updateSelected({ title: e.target.value })}
              />
            </div>

            <div className="field">
              <label>Description</label>
              <textarea
                className="textarea"
                rows={4}
                value={selected.description}
                onChange={(e) => updateSelected({ description: e.target.value })}
              />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
              <div className="field">
                <label>Assignee</label>
                <select
                  className="select"
                  value={selected.assigned_to ?? ''}
                  onChange={(e) =>
                    updateSelected({ assigned_to: e.target.value || null })
                  }
                >
                  <option value="">Unassigned</option>
                  {plan.developers.map((d) => (
                    <option key={d.id} value={d.email}>
                      {d.display_name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Estimate (hours)</label>
                <input
                  type="number"
                  className="input"
                  min={0}
                  step={0.5}
                  value={selected.estimate_hours}
                  onChange={(e) =>
                    updateSelected({ estimate_hours: Number(e.target.value) })
                  }
                />
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
              <div className="field">
                <label>Priority</label>
                <select
                  className="select"
                  value={selected.priority}
                  onChange={(e) =>
                    updateSelected({ priority: Number(e.target.value) })
                  }
                >
                  <option value={1}>1 · Critical</option>
                  <option value={2}>2 · High</option>
                  <option value={3}>3 · Medium</option>
                  <option value={4}>4 · Low</option>
                </select>
              </div>
              <div className="field">
                <label>Tags (comma-separated)</label>
                <input
                  className="input"
                  value={selected.tags.join(', ')}
                  onChange={(e) =>
                    updateSelected({
                      tags: e.target.value
                        .split(',')
                        .map((t) => t.trim())
                        .filter(Boolean),
                    })
                  }
                />
              </div>
            </div>

            <p className="event-drawer-hint">
              Edits are kept locally. Click <em>Recalculate calendar</em> to
              re-spread the timeline, or <em>Publish to Azure DevOps</em> when
              ready.
            </p>
          </aside>
        )}
      </div>
    </div>
  );
}

