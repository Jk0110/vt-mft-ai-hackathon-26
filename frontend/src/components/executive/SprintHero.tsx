import { Calendar, Clock, Target } from 'lucide-react';
import type { SprintSnapshot } from '@/types';

const HEALTH_COPY: Record<string, { label: string; color: string; bg: string }> = {
  green: { label: 'On track', color: 'var(--success)', bg: 'var(--success-bg)' },
  amber: { label: 'Needs attention', color: 'var(--warning)', bg: 'var(--warning-bg)' },
  red: { label: 'At risk', color: 'var(--danger)', bg: 'var(--danger-bg)' },
};

interface Props {
  sprint: SprintSnapshot;
  hoursBurned: number;
  hoursEstimated: number;
}

export default function SprintHero({ sprint, hoursBurned, hoursEstimated }: Props) {
  const health = HEALTH_COPY[sprint.health] ?? HEALTH_COPY.green;
  const hasSprint = !!sprint.name;
  const burnPct = hoursEstimated > 0 ? Math.min(100, Math.round((hoursBurned / hoursEstimated) * 100)) : 0;

  return (
    <div className="exec-sprint-hero">
      <div className="exec-sprint-head">
        <div>
          <div className="exec-sprint-eyebrow">
            <Target size={14} /> Current sprint
          </div>
          <h2 className="exec-sprint-title">
            {hasSprint ? sprint.name : 'No active iteration detected'}
          </h2>
          {sprint.summary && <p className="exec-sprint-summary">{sprint.summary}</p>}
        </div>
        <span
          className="exec-sprint-health"
          style={{ background: health.bg, color: health.color }}
        >
          ● {health.label}
        </span>
      </div>

      <div className="exec-sprint-stats">
        <Stat
          icon={<Calendar size={14} />}
          label="Window"
          value={
            sprint.start_date && sprint.end_date
              ? `${sprint.start_date} → ${sprint.end_date}`
              : '—'
          }
        />
        <Stat
          icon={<Clock size={14} />}
          label="Days remaining"
          value={sprint.days_remaining != null ? `${sprint.days_remaining}` : '—'}
        />
        <Stat
          label="Items"
          value={`${sprint.completed_items}/${sprint.planned_items}`}
          hint={`${sprint.in_progress_items} in flight · ${sprint.blocked_items} blocked`}
        />
        <Stat
          label="Hours burned"
          value={hoursEstimated > 0 ? `${hoursBurned}h / ${hoursEstimated}h` : `${hoursBurned}h`}
          hint={hoursEstimated > 0 ? `${burnPct}% of budget` : undefined}
        />
      </div>

      <div className="exec-sprint-bars">
        <ProgressRow
          label="Sprint completion"
          pct={sprint.progress_pct}
          color={health.color}
        />
        {hoursEstimated > 0 && (
          <ProgressRow
            label="Hours burn"
            pct={burnPct}
            color={burnPct > 100 ? 'var(--danger)' : 'var(--ado-blue)'}
          />
        )}
      </div>
    </div>
  );
}

function Stat({
  icon,
  label,
  value,
  hint,
}: {
  icon?: React.ReactNode;
  label: string;
  value: string;
  hint?: string;
}) {
  return (
    <div className="exec-sprint-stat">
      <div className="exec-sprint-stat-label">
        {icon}
        {label}
      </div>
      <div className="exec-sprint-stat-value">{value}</div>
      {hint && <div className="exec-sprint-stat-hint">{hint}</div>}
    </div>
  );
}

function ProgressRow({ label, pct, color }: { label: string; pct: number; color: string }) {
  const clamped = Math.max(0, Math.min(100, pct || 0));
  return (
    <div className="exec-progress-row">
      <div className="exec-progress-row-head">
        <span>{label}</span>
        <strong>{Math.round(pct)}%</strong>
      </div>
      <div className="exec-progress-track">
        <div
          className="exec-progress-fill"
          style={{ width: `${clamped}%`, background: color }}
        />
      </div>
    </div>
  );
}
