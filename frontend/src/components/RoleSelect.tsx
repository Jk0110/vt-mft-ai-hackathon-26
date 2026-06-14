/**
 * Full-screen role picker shown when no role is selected yet.
 *
 * Modern landing screen — animated mesh gradient backdrop, frosted glass
 * cards, Azure DevOps brand mark. Picking a role persists it and routes
 * the user to that persona's home page.
 */
import { ArrowRight, Code2, KanbanSquare, LayoutDashboard, Sparkles } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useRole } from '@/lib/RoleContext';
import { ROLE_CONFIG, homeFor } from '@/lib/roles';
import type { Role } from '@/lib/userId';
import { cn } from '@/lib/utils';

const ROLE_META: Record<Role, {
  icon: typeof Code2;
  gradient: string;
  iconRing: string;
  iconBg: string;
  iconText: string;
  badge: string;
}> = {
  developer: {
    icon: Code2,
    gradient: 'from-sky-400/30 via-cyan-300/15 to-transparent',
    iconRing: 'ring-sky-300/40',
    iconBg: 'bg-gradient-to-br from-sky-400/90 to-cyan-500/90',
    iconText: 'text-white',
    badge: 'Engineering',
  },
  manager: {
    icon: KanbanSquare,
    gradient: 'from-blue-400/30 via-indigo-300/15 to-transparent',
    iconRing: 'ring-blue-300/40',
    iconBg: 'bg-gradient-to-br from-blue-500/90 to-indigo-600/90',
    iconText: 'text-white',
    badge: 'Delivery',
  },
  executive: {
    icon: LayoutDashboard,
    gradient: 'from-violet-400/30 via-fuchsia-300/15 to-transparent',
    iconRing: 'ring-violet-300/40',
    iconBg: 'bg-gradient-to-br from-violet-500/90 to-fuchsia-500/90',
    iconText: 'text-white',
    badge: 'Leadership',
  },
};

interface Props {
  onSelected?: (role: Role) => void;
}

export default function RoleSelect({ onSelected }: Props) {
  const { setRole } = useRole();
  const navigate = useNavigate();

  const choose = (role: Role) => {
    console.info('[role] user picked role from selection screen:', role);
    setRole(role);
    navigate(homeFor(role), { replace: true });
    onSelected?.(role);
  };

  const roles = Object.keys(ROLE_CONFIG) as Role[];

  return (
    <div className="relative isolate min-h-screen overflow-hidden bg-[#0b1a33] text-white">
      {/* Animated mesh gradient backdrop */}
      <div aria-hidden className="pointer-events-none absolute inset-0 -z-10">
        <div className="absolute -top-32 -left-32 size-[520px] rounded-full bg-blue-500/25 blur-[120px] animate-pulse [animation-duration:8s]" />
        <div className="absolute top-1/3 -right-40 size-[600px] rounded-full bg-violet-500/20 blur-[140px] animate-pulse [animation-duration:11s] [animation-delay:1s]" />
        <div className="absolute -bottom-40 left-1/3 size-[560px] rounded-full bg-cyan-400/15 blur-[140px] animate-pulse [animation-duration:13s] [animation-delay:2s]" />
        <div
          className="absolute inset-0 opacity-[0.04]"
          style={{
            backgroundImage:
              'linear-gradient(rgba(255,255,255,0.4) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.4) 1px, transparent 1px)',
            backgroundSize: '48px 48px',
            maskImage: 'radial-gradient(circle at center, black 30%, transparent 80%)',
          }}
        />
      </div>

      <div className="relative mx-auto flex min-h-screen max-w-6xl flex-col items-center justify-center px-6 py-16">
        {/* Brand block */}
        <div className="mb-14 flex flex-col items-center text-center">
          <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-4 py-1.5 backdrop-blur-md">
            <Sparkles className="size-3.5 text-cyan-300" />
            <span className="text-[11px] font-medium uppercase tracking-[0.18em] text-white/80">
              Easy DevOps AI · Azure DevOps Edition
            </span>
          </div>
          <h1 className="bg-gradient-to-br from-white via-white to-white/60 bg-clip-text text-5xl font-bold leading-[1.05] tracking-tight text-transparent sm:text-6xl">
            Sign in as your persona
          </h1>
          <p className="mt-4 max-w-xl text-base font-normal text-white/65 sm:text-[15px]">
            Tailored workflows for engineering, delivery, and leadership — each with the
            tools, signals, and AI agents your role actually needs.
          </p>
        </div>

        {/* Role cards */}
        <div className="grid w-full grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {roles.map((role) => {
            const cfg = ROLE_CONFIG[role];
            const meta = ROLE_META[role];
            const Icon = meta.icon;
            return (
              <button
                key={role}
                onClick={() => choose(role)}
                className={cn(
                  'group relative flex flex-col items-stretch overflow-hidden rounded-2xl',
                  'border border-white/15 bg-white/[0.06] p-6 text-left backdrop-blur-xl',
                  'shadow-[0_8px_32px_rgba(0,0,0,0.20)]',
                  'transition-all duration-300 ease-out',
                  'hover:-translate-y-1 hover:border-white/30 hover:bg-white/[0.10]',
                  'hover:shadow-[0_24px_60px_rgba(0,120,212,0.30)]',
                  'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300 focus-visible:ring-offset-2 focus-visible:ring-offset-[#0b1a33]',
                )}
              >
                {/* Soft top-corner glow specific to role */}
                <div
                  aria-hidden
                  className={cn(
                    'pointer-events-none absolute -top-20 -right-16 size-56 rounded-full bg-gradient-to-br blur-3xl transition-opacity duration-500',
                    meta.gradient,
                    'opacity-60 group-hover:opacity-100',
                  )}
                />

                {/* Top row: icon + badge */}
                <div className="mb-5 flex items-center justify-between">
                  <span
                    className={cn(
                      'inline-flex size-12 items-center justify-center rounded-xl ring-1 ring-inset shadow-lg',
                      meta.iconBg,
                      meta.iconText,
                      meta.iconRing,
                    )}
                  >
                    <Icon className="size-5" />
                  </span>
                  <span className="rounded-full border border-white/15 bg-black/20 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-white/70">
                    {meta.badge}
                  </span>
                </div>

                <h3 className="text-xl font-semibold tracking-tight text-white">
                  {cfg.label}
                </h3>
                <p className="mt-2 min-h-[60px] text-[13.5px] leading-relaxed text-white/65">
                  {cfg.blurb}
                </p>

                {/* Divider */}
                <div className="mt-5 h-px w-full bg-gradient-to-r from-transparent via-white/15 to-transparent" />

                {/* CTA */}
                <div className="mt-4 flex items-center justify-between text-[13px] font-medium text-white/80 transition-colors group-hover:text-white">
                  <span>
                    Continue to <span className="font-mono text-white/60">{homeFor(role)}</span>
                  </span>
                  <span className="inline-flex size-8 items-center justify-center rounded-full bg-white/10 transition-all duration-300 group-hover:translate-x-1 group-hover:bg-cyan-400/20">
                    <ArrowRight className="size-4" />
                  </span>
                </div>
              </button>
            );
          })}
        </div>

        {/* Footer line */}
        <p className="mt-12 text-center text-xs text-white/40">
          Your selection is remembered on this device. Switch roles anytime from the header.
        </p>
      </div>
    </div>
  );
}
