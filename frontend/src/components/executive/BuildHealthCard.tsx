import { CheckCircle2, Clock, Rocket, XCircle } from 'lucide-react';
import type { BuildHealth } from '@/types';
import { BuildTrendChart } from './Charts';

interface Props {
  data: BuildHealth;
}

export default function BuildHealthCard({ data }: Props) {
  const successColor =
    data.success_rate_pct >= 90
      ? 'var(--success)'
      : data.success_rate_pct >= 75
      ? 'var(--warning)'
      : 'var(--danger)';

  return (
    <div className="exec-build">
      <div className="exec-build-summary">
        <Tile
          icon={<Rocket size={14} />}
          label="Success rate"
          value={`${data.success_rate_pct}%`}
          color={successColor}
        />
        <Tile
          icon={<CheckCircle2 size={14} />}
          label="Succeeded"
          value={data.succeeded}
          color="var(--success)"
        />
        <Tile
          icon={<XCircle size={14} />}
          label="Failed"
          value={data.failed}
          color="var(--danger)"
        />
        <Tile
          icon={<Clock size={14} />}
          label="Avg duration"
          value={data.avg_duration_min != null ? `${data.avg_duration_min}m` : '—'}
          color="var(--ado-blue)"
        />
      </div>
      <BuildTrendChart data={data.trend} />
      <div className="exec-build-foot">
        <span>{data.total} builds analysed</span>
        <span>·</span>
        <span>{data.last_24h} in last 24h</span>
        {data.running > 0 && (
          <>
            <span>·</span>
            <span style={{ color: 'var(--ado-blue)' }}>{data.running} in progress</span>
          </>
        )}
      </div>
    </div>
  );
}

function Tile({
  icon,
  label,
  value,
  color,
}: {
  icon: React.ReactNode;
  label: string;
  value: string | number;
  color: string;
}) {
  return (
    <div className="exec-build-tile">
      <div className="exec-build-tile-label" style={{ color }}>
        {icon} {label}
      </div>
      <div className="exec-build-tile-value">{value}</div>
    </div>
  );
}
