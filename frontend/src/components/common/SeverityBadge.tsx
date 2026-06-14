import type { Severity } from '@/types';
import clsx from 'clsx';

export default function SeverityBadge({ severity }: { severity: Severity }) {
  return <span className={clsx('badge', `badge-${severity}`)}>{severity}</span>;
}
