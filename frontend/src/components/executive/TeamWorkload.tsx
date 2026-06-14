import { User } from 'lucide-react';
import type { TeamMember } from '@/types';

interface Props {
  members: TeamMember[];
}

export default function TeamWorkload({ members }: Props) {
  if (!members?.length) {
    return <p style={{ color: 'var(--text-2)', margin: 0 }}>No team activity yet.</p>;
  }

  const maxLoad = Math.max(...members.map((m) => m.active_items + m.completed_items), 1);

  return (
    <div className="exec-team">
      <table className="table exec-team-table">
        <thead>
          <tr>
            <th>Member</th>
            <th>Active</th>
            <th>Completed</th>
            <th>Bugs</th>
            <th>Hours rem.</th>
            <th style={{ width: 220 }}>Workload</th>
          </tr>
        </thead>
        <tbody>
          {members.map((m) => {
            const total = m.active_items + m.completed_items;
            const completedPct = total ? Math.round((m.completed_items / total) * 100) : 0;
            const widthPct = Math.round((total / maxLoad) * 100);
            return (
              <tr key={m.display_name}>
                <td>
                  <div className="exec-team-name">
                    <span className="exec-team-avatar">
                      <User size={14} />
                    </span>
                    {m.display_name}
                  </div>
                </td>
                <td>{m.active_items}</td>
                <td>{m.completed_items}</td>
                <td>
                  {m.bugs > 0 ? (
                    <span className="badge badge-high">{m.bugs}</span>
                  ) : (
                    <span style={{ color: 'var(--text-3)' }}>0</span>
                  )}
                </td>
                <td>{m.hours_remaining ? `${m.hours_remaining}h` : '—'}</td>
                <td>
                  <div className="exec-team-bar">
                    <div className="exec-team-bar-track" style={{ width: `${widthPct}%` }}>
                      <div
                        className="exec-team-bar-completed"
                        style={{ width: `${completedPct}%` }}
                      />
                    </div>
                    <span className="exec-team-bar-count">{total}</span>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
