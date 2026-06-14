import {
  Bug,
  CheckCircle2,
  Flag,
  ListChecks,
  Rocket,
  Target,
  TrendingDown,
  TrendingUp,
  Users,
  Wallet,
  type LucideIcon,
} from 'lucide-react';
import type { KPI } from '@/types';
import { Card, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { cn } from '@/lib/utils';

const ICONS: Record<string, LucideIcon> = {
  Target,
  ListChecks,
  Bug,
  Rocket,
  CheckCircle2,
  Wallet,
  Users,
  Flag,
};

type Status = 'green' | 'amber' | 'red';

const STATUS_STYLES: Record<Status, { bar: string; icon: string; iconBg: string; pill: string }> = {
  green: {
    bar: 'bg-[var(--success)]',
    icon: 'text-[var(--success)]',
    iconBg: 'bg-[var(--success-bg)]',
    pill: 'bg-[var(--success-bg)] text-[var(--success)] border-transparent',
  },
  amber: {
    bar: 'bg-[var(--warning)]',
    icon: 'text-[var(--warning)]',
    iconBg: 'bg-[var(--warning-bg)]',
    pill: 'bg-[var(--warning-bg)] text-[var(--warning)] border-transparent',
  },
  red: {
    bar: 'bg-[var(--danger)]',
    icon: 'text-[var(--danger)]',
    iconBg: 'bg-[var(--danger-bg)]',
    pill: 'bg-[var(--danger-bg)] text-[var(--danger)] border-transparent',
  },
};

const NEUTRAL_STYLES = {
  bar: 'bg-[var(--ado-blue)]',
  icon: 'text-[var(--ado-blue)]',
  iconBg: 'bg-[var(--ado-blue-light)]',
  pill: 'bg-[var(--ado-blue-light)] text-[var(--ado-blue)] border-transparent',
};

export default function KpiCards({ kpis }: { kpis: KPI[] }) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {kpis.map((k, i) => {
        const Icon: LucideIcon = (k.icon && ICONS[k.icon]) || Target;
        const status = (k.status as Status | undefined) ?? null;
        const styles = status ? STATUS_STYLES[status] : NEUTRAL_STYLES;

        return (
          <Card
            key={i}
            className="relative overflow-hidden border-[var(--border)] bg-card py-4 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md"
          >
            {/* Left accent strip */}
            <span className={cn('absolute inset-y-0 left-0 w-1', styles.bar)} aria-hidden />

            <CardContent className="px-4">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span
                    className={cn(
                      'flex size-8 items-center justify-center rounded-md',
                      styles.iconBg,
                      styles.icon,
                    )}
                  >
                    <Icon className="size-4" />
                  </span>
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-2)]">
                    {k.label}
                  </span>
                </div>
                {status && (
                  <Badge variant="outline" className={cn('text-[10px] uppercase tracking-wide', styles.pill)}>
                    {status}
                  </Badge>
                )}
              </div>

              <div className="mt-3 flex items-baseline gap-1.5">
                <span className="text-3xl font-bold leading-none tracking-tight text-[var(--text-0)] tabular-nums">
                  {k.value}
                </span>
                {k.unit && (
                  <span className="text-sm font-medium text-[var(--text-2)]">{k.unit}</span>
                )}
                {typeof k.trend === 'number' && k.trend !== 0 && (
                  <span
                    className={cn(
                      'ml-auto inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[11px] font-semibold tabular-nums',
                      k.trend > 0
                        ? 'bg-[var(--success-bg)] text-[var(--success)]'
                        : 'bg-[var(--danger-bg)] text-[var(--danger)]',
                    )}
                  >
                    {k.trend > 0 ? <TrendingUp className="size-3" /> : <TrendingDown className="size-3" />}
                    {Math.abs(k.trend)}%
                  </span>
                )}
              </div>

              {k.hint && (
                <div className="mt-2 line-clamp-2 text-xs leading-relaxed text-[var(--text-2)]">
                  {k.hint}
                </div>
              )}
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}