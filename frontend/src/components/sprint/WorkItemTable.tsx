import { useMemo } from 'react';
import { Plus, Trash2 } from 'lucide-react';
import type { Developer, SprintPlan, WorkItemDraft, WorkItemType } from '@/types';

interface Props {
  plan: SprintPlan;
  onChange: (plan: SprintPlan) => void;
}

const TYPE_BADGE: Record<WorkItemType, string> = {
  Epic: 'wi-badge wi-badge-epic',
  Feature: 'wi-badge wi-badge-feature',
  'User Story': 'wi-badge wi-badge-story',
  Task: 'wi-badge wi-badge-task',
  Bug: 'wi-badge wi-badge-bug',
};

/**
 * Polished sprint backlog editor.
 *
 * Rows are sorted hierarchically (Epic → Feature → Story → Task) so the
 * manager sees the breakdown structure. Each row provides inline editors
 * for type / title / description / parent / assignee / hours / priority.
 *
 * The assignee dropdown always lists every confirmed team member, even
 * when the agent left the work item unassigned, so the manager can
 * quickly distribute work.
 */
export default function WorkItemTable({ plan, onChange }: Props) {
  const developers: Developer[] = plan.developers ?? [];

  // Lookup: temp_id -> assignee, used to highlight unassigned rows
  const orderedRows = useMemo(() => sortHierarchy(plan.work_items), [plan.work_items]);

  const update = (tempId: string, patch: Partial<WorkItemDraft>) => {
    const next = plan.work_items.map((w) =>
      w.temp_id === tempId ? { ...w, ...patch } : w,
    );
    onChange({ ...plan, work_items: next });
  };

  const remove = (tempId: string) => {
    const next = plan.work_items.filter((w) => w.temp_id !== tempId);
    onChange({ ...plan, work_items: next });
  };

  const add = () => {
    const next: WorkItemDraft = {
      temp_id: `T-${Date.now().toString(36)}`,
      type: 'Task',
      title: 'New task',
      description: '',
      parent_temp_id: null,
      assigned_to: null,
      estimate_hours: 4,
      priority: 2,
      start_date: null,
      end_date: null,
      tags: [],
    };
    onChange({ ...plan, work_items: [...plan.work_items, next] });
  };

  return (
    <div className="wi-table-wrap">
      <div className="wi-table-meta">
        <span>{plan.work_items.length} work items</span>
        <span className="muted">
          {developers.length > 0
            ? `${developers.length} developers available for assignment`
            : 'No developers in the roster — assignments will stay unassigned'}
        </span>
      </div>

      <div className="wi-table-scroll">
        <table className="wi-table">
          <colgroup>
            <col style={{ width: 110 }} />
            <col />
            <col style={{ width: 200 }} />
            <col style={{ width: 200 }} />
            <col style={{ width: 90 }} />
            <col style={{ width: 130 }} />
            <col style={{ width: 40 }} />
          </colgroup>
          <thead>
            <tr>
              <th>Type</th>
              <th>Title & description</th>
              <th>Parent</th>
              <th>Assignee</th>
              <th>Hours</th>
              <th>Priority</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {orderedRows.map((w) => {
              const indent = depthFor(w, plan.work_items);
              return (
                <tr
                  key={w.temp_id}
                  className={`wi-row wi-row-${w.type.replace(' ', '-').toLowerCase()}`}
                >
                  <td>
                    <span className={TYPE_BADGE[w.type]}>{w.type}</span>
                  </td>
                  <td>
                    <div
                      className="wi-title-cell"
                      style={{ paddingLeft: indent * 18 }}
                    >
                      <input
                        className="input wi-title-input"
                        value={w.title}
                        onChange={(e) => update(w.temp_id, { title: e.target.value })}
                      />
                      <textarea
                        className="textarea wi-desc-input"
                        value={w.description}
                        placeholder="Description / acceptance criteria"
                        onChange={(e) =>
                          update(w.temp_id, { description: e.target.value })
                        }
                      />
                    </div>
                  </td>
                  <td>
                    <select
                      className="select"
                      value={w.parent_temp_id ?? ''}
                      onChange={(e) =>
                        update(w.temp_id, {
                          parent_temp_id: e.target.value || null,
                        })
                      }
                    >
                      <option value="">—</option>
                      {plan.work_items
                        .filter(
                          (p) =>
                            p.temp_id !== w.temp_id &&
                            ['Epic', 'Feature', 'User Story'].includes(p.type),
                        )
                        .map((p) => (
                          <option key={p.temp_id} value={p.temp_id}>
                            {p.temp_id} · {p.title}
                          </option>
                        ))}
                    </select>
                  </td>
                  <td>
                    <select
                      className={`select ${!w.assigned_to ? 'select-warning' : ''}`}
                      value={w.assigned_to ?? ''}
                      onChange={(e) =>
                        update(w.temp_id, { assigned_to: e.target.value || null })
                      }
                    >
                      <option value="">Unassigned</option>
                      {developers.map((d) => (
                        <option key={d.id || d.email} value={d.email}>
                          {d.display_name}
                        </option>
                      ))}
                      {/* If the agent assigned someone not in the current roster,
                          surface that value so it doesn't appear blank. */}
                      {w.assigned_to &&
                        !developers.some((d) => d.email === w.assigned_to) && (
                          <option value={w.assigned_to}>{w.assigned_to}</option>
                        )}
                    </select>
                  </td>
                  <td>
                    <input
                      type="number"
                      step={0.5}
                      min={0}
                      className="input wi-hours-input"
                      value={w.estimate_hours}
                      onChange={(e) =>
                        update(w.temp_id, { estimate_hours: Number(e.target.value) })
                      }
                    />
                  </td>
                  <td>
                    <select
                      className="select"
                      value={w.priority}
                      onChange={(e) =>
                        update(w.temp_id, { priority: Number(e.target.value) })
                      }
                    >
                      <option value={1}>1 · Critical</option>
                      <option value={2}>2 · High</option>
                      <option value={3}>3 · Medium</option>
                      <option value={4}>4 · Low</option>
                    </select>
                  </td>
                  <td style={{ textAlign: 'center' }}>
                    <button
                      className="btn btn-ghost wi-row-remove"
                      onClick={() => remove(w.temp_id)}
                      title="Remove"
                      aria-label="Remove work item"
                    >
                      <Trash2 size={14} />
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <button className="btn" style={{ marginTop: 12 }} onClick={add}>
        <Plus size={14} /> Add work item
      </button>
    </div>
  );
}

// ----- helpers -----------------------------------------------------------

function depthFor(item: WorkItemDraft, all: WorkItemDraft[]): number {
  let depth = 0;
  let cursor: WorkItemDraft | undefined = item;
  const seen = new Set<string>();
  while (cursor?.parent_temp_id && !seen.has(cursor.temp_id)) {
    seen.add(cursor.temp_id);
    cursor = all.find((p) => p.temp_id === cursor!.parent_temp_id);
    if (!cursor) break;
    depth += 1;
  }
  return depth;
}

/**
 * Sort work items so children follow their parent in tree order.
 * Falls back to insertion order for orphans / cycles.
 */
function sortHierarchy(items: WorkItemDraft[]): WorkItemDraft[] {
  const byParent = new Map<string | null, WorkItemDraft[]>();
  for (const it of items) {
    const key = it.parent_temp_id ?? null;
    const arr = byParent.get(key) ?? [];
    arr.push(it);
    byParent.set(key, arr);
  }
  const idsInPlan = new Set(items.map((i) => i.temp_id));
  const out: WorkItemDraft[] = [];
  const visited = new Set<string>();

  const walk = (parentId: string | null) => {
    const children = byParent.get(parentId) ?? [];
    for (const c of children) {
      if (visited.has(c.temp_id)) continue;
      visited.add(c.temp_id);
      out.push(c);
      walk(c.temp_id);
    }
  };

  walk(null);
  // Surface any items whose parent doesn't exist in the plan (orphans)
  for (const it of items) {
    if (visited.has(it.temp_id)) continue;
    if (it.parent_temp_id && !idsInPlan.has(it.parent_temp_id)) {
      out.push(it);
      visited.add(it.temp_id);
    }
  }
  // Anything still missing (cycles) — append last
  for (const it of items) {
    if (!visited.has(it.temp_id)) out.push(it);
  }
  return out;
}

