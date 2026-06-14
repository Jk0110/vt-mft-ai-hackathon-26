import { NavLink } from 'react-router-dom';
import { Code2, KanbanSquare, LayoutDashboard, Zap } from 'lucide-react';
import clsx from 'clsx';
import { useRole } from '@/lib/RoleContext';

const navGroups = [
  {
    section: 'AI Agents',
    links: [
      {
        to: '/developer',
        label: 'DevLab',
        icon: Code2,
        hint: 'Code review & docs',
      },
      {
        to: '/sprint',
        label: 'SprintForge',
        icon: KanbanSquare,
        hint: 'Sprint planning',
      },
      {
        to: '/executive',
        label: 'ExecPulse',
        icon: LayoutDashboard,
        hint: 'Executive overview',
      },
    ],
  },
];

export default function Sidebar() {
  const { canRoute } = useRole();

  // Only show nav links the current role is allowed to open.
  const visibleGroups = navGroups
    .map((group) => ({
      ...group,
      links: group.links.filter((link) => canRoute(link.to)),
    }))
    .filter((group) => group.links.length > 0);

  return (
    <aside className="sidebar">
      {visibleGroups.map((group) => (
        <div key={group.section} className="nav-group">
          <div className="nav-section">{group.section}</div>
          {group.links.map(({ to, label, icon: Icon, hint }) => (
            <NavLink
              key={`${group.section}-${label}`}
              to={to}
              className={({ isActive }) => clsx('nav-item', isActive && 'active')}
            >
              <Icon size={15} />
              <div>
                <div>{label}</div>
                <div className="nav-hint">{hint}</div>
              </div>
            </NavLink>
          ))}
        </div>
      ))}

      <div style={{ flex: 1 }} />
      <div style={{ padding: '12px 16px', borderTop: '1px solid rgba(255,255,255,0.08)' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <Zap size={13} color="rgba(255,255,255,0.5)" />
          <span style={{ fontSize: 11, color: 'rgba(255,255,255,0.45)', letterSpacing: '0.3px' }}>
            Powered by Agent Framework
          </span>
        </div>
      </div>
    </aside>
  );
}
