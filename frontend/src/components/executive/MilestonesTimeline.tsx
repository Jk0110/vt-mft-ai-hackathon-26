import { CheckCircle2, Clock, Flag, Layers } from 'lucide-react';
import type { Milestone, MilestoneSummary } from '@/types';

interface Props {
  data: MilestoneSummary;
}

export default function MilestonesTimeline({ data }: Props) {
  const sections: { key: keyof MilestoneSummary; label: string; icon: React.ReactNode; tone: string }[] = [
    {
      key: 'delivered',
      label: 'Recently delivered',
      icon: <CheckCircle2 size={14} />,
      tone: 'delivered',
    },
    { key: 'in_flight', label: 'In flight', icon: <Layers size={14} />, tone: 'in-flight' },
    { key: 'upcoming', label: 'Upcoming', icon: <Clock size={14} />, tone: 'upcoming' },
  ];

  const empty =
    !data.delivered.length && !data.in_flight.length && !data.upcoming.length;
  if (empty) {
    return (
      <p style={{ color: 'var(--text-2)', margin: 0 }}>
        No epics or features tracked yet — create some in Azure Boards to populate this view.
      </p>
    );
  }

  return (
    <div className="exec-milestones">
      {sections.map((section) => {
        const items = data[section.key] as Milestone[];
        if (!items.length) return null;
        return (
          <div key={section.key} className={`exec-milestone-col ${section.tone}`}>
            <div className="exec-milestone-head">
              <span>{section.icon}</span>
              <span>{section.label}</span>
              <span className="exec-milestone-count">{items.length}</span>
            </div>
            <ul className="exec-milestone-list">
              {items.map((m) => (
                <li key={`${section.tone}-${m.id}`} className="exec-milestone-card">
                  <div className="exec-milestone-card-head">
                    <Flag size={12} />
                    <span className="exec-milestone-type">{m.type}</span>
                    {m.due_date && <span className="exec-milestone-date">{m.due_date}</span>}
                  </div>
                  <div className="exec-milestone-title" title={m.title}>{m.title}</div>
                  <div className="exec-milestone-meta">
                    <span>#{m.id}</span>
                    {m.owner && <span>· {m.owner}</span>}
                    <span>· {m.state}</span>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </div>
  );
}
