import { useState } from 'react';
import { Users } from 'lucide-react';
import type { Developer } from '@/types';

interface Props {
  developers: Developer[];
  notes: string[];
  onChange: (devs: Developer[]) => void;
}

/**
 * Capacity confirmation step shown between fetching the ADO team and
 * generating the sprint plan. The manager can adjust per-developer hours
 * (and skills) before SprintForge builds the breakdown.
 */
export default function CapacityConfirm({
  developers,
  notes,
  onChange,
}: Props) {
  const [draft, setDraft] = useState<Developer[]>(developers);

  const update = (idx: number, patch: Partial<Developer>) => {
    const next = draft.map((d, i) => (i === idx ? { ...d, ...patch } : d));
    setDraft(next);
    onChange(next);
  };

  const totalCapacity = draft.reduce((s, d) => s + (d.available_hours || 0), 0);

  return (
    <div className="capacity-confirm">
      <div className="capacity-confirm-header">
        <Users size={16} />
        <div>
          <h3>Confirm developer capacity</h3>
          <p>Review capacity from Azure DevOps, adjust hours if needed, and optionally add each developer’s focus area.</p>
        </div>
      </div>

      {notes.length > 0 && (
        <div className="capacity-confirm-note">
          {notes.map((n, i) => <div key={i}>{n}</div>)}
        </div>
      )}

      <table className="table">
        <thead>
          <tr>
            <th>Developer</th>
            <th>Skills (comma-separated)</th>
            <th style={{ width: 140 }}>Capacity (hours)</th>
          </tr>
        </thead>
        <tbody>
          {draft.map((d, i) => (
            <tr key={d.id}>
              <td>
                <div style={{ fontWeight: 600 }}>{d.display_name}</div>
                <div style={{ fontSize: 11, color: 'var(--text-2)' }}>{d.email}</div>
              </td>
              <td>
                <input
                  className="input"
                  value={d.skills.join(', ')}
                  placeholder="Optional: Backend, Frontend, Testing, DevOps"
                  onChange={(e) =>
                    update(i, {
                      skills: e.target.value
                        .split(',')
                        .map((s) => s.trim())
                        .filter(Boolean),
                    })
                  }
                />
              </td>
              <td>
                <input
                  type="number"
                  className="input"
                  min={0}
                  step={1}
                  value={d.available_hours}
                  onChange={(e) =>
                    update(i, { available_hours: Number(e.target.value) })
                  }
                />
              </td>
            </tr>
          ))}
          {draft.length === 0 && (
            <tr>
              <td colSpan={3} style={{ color: 'var(--text-2)', fontStyle: 'italic' }}>
                No developers returned for this team. You can still generate a plan and assign people manually.
              </td>
            </tr>
          )}
        </tbody>
      </table>

      <div className="capacity-confirm-footer">
        <div className="capacity-confirm-total">
          <span className="muted">Total sprint capacity</span>
          <strong>{totalCapacity.toFixed(0)}h</strong>
        </div>
      </div>
    </div>
  );
}
