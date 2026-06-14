import clsx from 'clsx';
import type { Severity } from '@/types';

const ORDER: Severity[] = ['critical', 'high', 'medium', 'low'];

interface Props {
  findings: { severity: Severity }[];
}

export default function SeverityCounts({ findings }: Props) {
  const counts = ORDER.reduce<Record<Severity, number>>(
    (acc, sev) => {
      acc[sev] = findings.filter((f) => f.severity === sev).length;
      return acc;
    },
    { critical: 0, high: 0, medium: 0, low: 0 },
  );

  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 12 }}>
      <span className="badge" style={{ fontWeight: 700 }}>
        {findings.length} total
      </span>
      {ORDER.map((sev) => (
        <span
          key={sev}
          className={clsx('badge', `badge-${sev}`)}
          style={{ opacity: counts[sev] ? 1 : 0.45 }}
          title={`${counts[sev]} ${sev}`}
        >
          {counts[sev]} {sev}
        </span>
      ))}
    </div>
  );
}
