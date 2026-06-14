import { Badge } from '@/components/ui/badge';
import { Separator } from '@/components/ui/separator';

interface Props {
  title: string;
  subtitle?: string;
  persona?: string;
  right?: React.ReactNode;
}

export default function TopBar({ title, subtitle, persona, right }: Props) {
  return (
    <div className="topbar">
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-3">
          <h1 className="truncate">{title}</h1>
          {persona && (
            <>
              <Separator orientation="vertical" className="h-5 bg-[var(--border)]" />
              <Badge
                variant="outline"
                className="border-[#b3d7f5] bg-[var(--ado-blue-light)] text-[11px] font-semibold uppercase tracking-wider text-[var(--ado-blue)]"
              >
                {persona}
              </Badge>
            </>
          )}
        </div>
        {subtitle && <p className="subtitle">{subtitle}</p>}
      </div>
      {right && <div className="flex shrink-0 items-center gap-2">{right}</div>}
    </div>
  );
}
