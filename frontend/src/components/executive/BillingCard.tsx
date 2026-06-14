import { AlertCircle, DollarSign, TrendingUp } from 'lucide-react';
import type { BillingSummary } from '@/types';

interface Props {
  data: BillingSummary;
}

export default function BillingCard({ data }: Props) {
  const burnPct = Math.round(data.burn_pct ?? 0);
  const sprintPct =
    data.sprint_estimated_hours > 0
      ? Math.round((data.sprint_completed_hours / data.sprint_estimated_hours) * 100)
      : 0;
  const fillColor = data.over_budget
    ? 'var(--danger)'
    : burnPct >= 80
    ? 'var(--warning)'
    : 'var(--ado-blue)';

  if (!data.total_estimated_hours && !data.completed_hours) {
    return (
      <p style={{ color: 'var(--text-2)', margin: 0 }}>
        No effort tracked yet. Add Original Estimate / Completed Work hours in Azure Boards
        to enable billing analytics.
      </p>
    );
  }

  return (
    <div className="exec-billing">
      <div className="exec-billing-row">
        <div className="exec-billing-stat">
          <div className="exec-billing-label">
            <DollarSign size={13} /> Hours burned
          </div>
          <div className="exec-billing-value">
            {data.completed_hours}
            <span className="exec-billing-unit">h</span>
          </div>
          <div className="exec-billing-hint">
            of {data.total_estimated_hours}h budget
          </div>
        </div>
        <div className="exec-billing-stat">
          <div className="exec-billing-label">
            <TrendingUp size={13} /> Remaining
          </div>
          <div className="exec-billing-value">
            {data.remaining_hours}
            <span className="exec-billing-unit">h</span>
          </div>
          <div className="exec-billing-hint">to deliver scope</div>
        </div>
        <div className="exec-billing-stat">
          <div className="exec-billing-label">
            <AlertCircle size={13} /> Sprint burn
          </div>
          <div className="exec-billing-value">
            {data.sprint_completed_hours}
            <span className="exec-billing-unit">h</span>
          </div>
          <div className="exec-billing-hint">
            {data.sprint_estimated_hours > 0
              ? `of ${data.sprint_estimated_hours}h planned`
              : 'no sprint estimate'}
          </div>
        </div>
      </div>

      <div className="exec-billing-progress">
        <div className="exec-progress-row-head">
          <span>Overall budget burn</span>
          <strong style={{ color: fillColor }}>{burnPct}%</strong>
        </div>
        <div className="exec-progress-track">
          <div
            className="exec-progress-fill"
            style={{ width: `${Math.min(100, burnPct)}%`, background: fillColor }}
          />
          {burnPct > 100 && (
            <div
              className="exec-progress-overflow"
              style={{ width: `${Math.min(100, burnPct - 100)}%` }}
            />
          )}
        </div>
      </div>

      {data.sprint_estimated_hours > 0 && (
        <div className="exec-billing-progress">
          <div className="exec-progress-row-head">
            <span>Current sprint burn</span>
            <strong>{sprintPct}%</strong>
          </div>
          <div className="exec-progress-track">
            <div
              className="exec-progress-fill"
              style={{
                width: `${Math.min(100, sprintPct)}%`,
                background: 'var(--ado-blue)',
              }}
            />
          </div>
        </div>
      )}

      {data.over_budget && (
        <div className="exec-billing-alert">
          <AlertCircle size={14} /> Project is over budget — escalate scope or capacity.
        </div>
      )}
    </div>
  );
}
