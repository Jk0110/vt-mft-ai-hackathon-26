import { Bell, HelpCircle, Settings, UserCog } from 'lucide-react';
import Sidebar from './Sidebar';
import { useRole } from '@/lib/RoleContext';
import { ROLE_CONFIG } from '@/lib/roles';
import { Button } from '@/components/ui/button';
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip';

export default function Layout({ children }: { children: React.ReactNode }) {
  const { role, clearRole } = useRole();

  return (
    <TooltipProvider delayDuration={200}>
      <div className="app-shell">
        {/* ── Global header ─────────────────────────────────── */}
        <header className="global-header">
          <div className="org-logo">
            {/* Azure DevOps infinity logo */}
            <svg viewBox="0 0 18 18" xmlns="http://www.w3.org/2000/svg">
              <path d="M0 12.8V5.6L4.8 0l3.2 2.4L3.2 7.2V12L0 12.8zm4.8-1.6L18 7.2V18l-4.8-.8v-4.8L7.2 14.4 4.8 11.2z" />
            </svg>
          </div>
          <span className="org-name">Azure DevOps</span>
          <span className="header-divider" />
          <span className="app-title">Easy DevOps AI</span>
          <span className="header-spacer" />
          <div className="header-actions">
            {role && (
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={clearRole}
                    className="h-8 gap-2 px-3 text-white/90 hover:bg-white/10 hover:text-white"
                  >
                    <UserCog className="size-4" />
                    <span className="text-xs font-semibold tracking-wide">
                      {ROLE_CONFIG[role].label}
                    </span>
                  </Button>
                </TooltipTrigger>
                <TooltipContent>Switch role</TooltipContent>
              </Tooltip>
            )}
            <Tooltip>
              <TooltipTrigger asChild>
                <Button variant="ghost" size="icon" className="size-8 text-white/70 hover:bg-white/10 hover:text-white">
                  <Settings className="size-4" />
                </Button>
              </TooltipTrigger>
              <TooltipContent>Settings</TooltipContent>
            </Tooltip>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button variant="ghost" size="icon" className="size-8 text-white/70 hover:bg-white/10 hover:text-white">
                  <Bell className="size-4" />
                </Button>
              </TooltipTrigger>
              <TooltipContent>Notifications</TooltipContent>
            </Tooltip>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button variant="ghost" size="icon" className="size-8 text-white/70 hover:bg-white/10 hover:text-white">
                  <HelpCircle className="size-4" />
                </Button>
              </TooltipTrigger>
              <TooltipContent>Help</TooltipContent>
            </Tooltip>
          </div>
        </header>

        {/* ── Sidebar ───────────────────────────────────────── */}
        <Sidebar />

        {/* ── Page content ──────────────────────────────────── */}
        <main className="main">{children}</main>
      </div>
    </TooltipProvider>
  );
}
