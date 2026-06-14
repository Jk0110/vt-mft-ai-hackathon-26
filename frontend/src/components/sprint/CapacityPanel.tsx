import type { SprintPlan } from '@/types';

interface Props {
  plan: SprintPlan;
}

export default function CapacityPanel({ plan }: Props) {
  const totals = plan.developers.map((d) => {
    const assigned = plan.work_items
      .filter((w) => w.assigned_to === d.email)
      .reduce((sum, w) => sum + (w.estimate_hours || 0), 0);
    const capacity = d.available_hours || 0;
    const ratio = capacity > 0 ? assigned / capacity : 0;
    return { dev: d, assigned, capacity, ratio };
  });

  return (
    <table className="table">
      <thead>
        <tr>
          <th>Developer</th>
          <th>Skills</th>
          <th>Capacity (h)</th>
          <th>Assigned (h)</th>
          <th>Load</th>
        </tr>
      </thead>
      <tbody>
        {totals.map(({ dev, assigned, capacity, ratio }) => {
          const overloaded = ratio > 1;
          const color = overloaded ? 'var(--danger)' : ratio > 0.85 ? 'var(--warning)' : 'var(--success)';
          return (
            <tr key={dev.id}>
              <td>
                <div style={{ fontWeight: 600 }}>{dev.display_name}</div>
                <div style={{ fontSize: 11, color: 'var(--text-2)' }}>{dev.email}</div>
              </td>
              <td style={{ fontSize: 12 }}>{dev.skills.join(', ') || '—'}</td>
              <td>{capacity.toFixed(1)}</td>
              <td style={{ color }}>{assigned.toFixed(1)}</td>
              <td style={{ minWidth: 140 }}>
                <div style={{ background: 'var(--bg-1)', height: 8, borderRadius: 4, overflow: 'hidden' }}>
                  <div
                    style={{
                      width: `${Math.min(100, ratio * 100)}%`,
                      background: color,
                      height: '100%',
                    }}
                  />
                </div>
                <div style={{ fontSize: 11, color: 'var(--text-2)', marginTop: 2 }}>
                  {(ratio * 100).toFixed(0)}%
                </div>
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
