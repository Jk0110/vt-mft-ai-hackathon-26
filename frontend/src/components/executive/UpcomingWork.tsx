import { ArrowRight } from 'lucide-react';
import type { UpcomingItem } from '@/types';

interface Props {
  items: UpcomingItem[];
}

const TYPE_COLOR: Record<string, string> = {
  Feature: '#7160e8',
  'User Story': '#0078d4',
  Task: '#605e5c',
  Bug: '#a4262c',
  Epic: '#d83b01',
};

export default function UpcomingWork({ items }: Props) {
  if (!items.length) {
    return (
      <p style={{ color: 'var(--text-2)', margin: 0 }}>
        No additional work scheduled outside the current sprint.
      </p>
    );
  }
  return (
    <ul className="exec-upcoming">
      {items.map((it) => (
        <li key={it.id} className="exec-upcoming-row">
          <span
            className="exec-upcoming-type"
            style={{
              background: `${TYPE_COLOR[it.type] ?? '#605e5c'}22`,
              color: TYPE_COLOR[it.type] ?? '#605e5c',
            }}
          >
            {it.type || 'Item'}
          </span>
          <div className="exec-upcoming-body">
            <div className="exec-upcoming-title" title={it.title}>{it.title}</div>
            <div className="exec-upcoming-meta">
              #{it.id}
              {it.owner && <span> · {it.owner}</span>}
              {it.iteration && <span> · {it.iteration}</span>}
              {it.estimate_hours ? <span> · {it.estimate_hours}h</span> : null}
            </div>
          </div>
          <span className="exec-upcoming-state">{it.state}</span>
          {it.priority ? (
            <span className="exec-upcoming-priority">P{it.priority}</span>
          ) : (
            <ArrowRight size={14} color="var(--text-3)" />
          )}
        </li>
      ))}
    </ul>
  );
}
