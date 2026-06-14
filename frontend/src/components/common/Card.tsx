import { cn } from '@/lib/utils';

interface Props extends React.HTMLAttributes<HTMLDivElement> {
  title?: string;
  right?: React.ReactNode;
  /** Disable the inner padding wrapper (useful when embedding tables that
   *  manage their own padding). */
  bodyClassName?: string;
}

/**
 * Generic card wrapper used across the app.
 *
 * Visuals come from the global ``.card`` / ``.card-header`` CSS rules
 * (kept stable for back-compat with dozens of existing call sites).
 * The shadcn token bridge defined in `index.css` means Tailwind utility
 * classes also work alongside the legacy classes.
 */
export default function Card({
  title,
  right,
  className,
  bodyClassName,
  children,
  style,
  ...rest
}: Props) {
  const hasHeader = Boolean(title || right);
  return (
    <div className={cn('card group relative transition-shadow hover:shadow-md', className)} style={style} {...rest}>
      {hasHeader && (
        <div className="card-header">
          {title && <h3>{title}</h3>}
          {right && <div className="flex items-center gap-2">{right}</div>}
        </div>
      )}
      <div className={cn('px-5 py-4', bodyClassName)}>{children}</div>
    </div>
  );
}
