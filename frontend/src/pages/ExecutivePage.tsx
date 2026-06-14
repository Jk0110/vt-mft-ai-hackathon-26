import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  AlertTriangle,
  Boxes,
  CheckCircle2,
  RefreshCw,
  Rocket,
  TrendingUp,
} from 'lucide-react';
import TopBar from '@/components/layout/TopBar';
import Card from '@/components/common/Card';
import Spinner from '@/components/common/Spinner';
import KpiCards from '@/components/executive/KpiCards';
import SprintHero from '@/components/executive/SprintHero';
import MilestonesTimeline from '@/components/executive/MilestonesTimeline';
import TeamWorkload from '@/components/executive/TeamWorkload';
import BillingCard from '@/components/executive/BillingCard';
import UpcomingWork from '@/components/executive/UpcomingWork';
import BuildHealthCard from '@/components/executive/BuildHealthCard';
import {
  BurndownChart,
  VelocityChart,
  WorkflowDonut,
} from '@/components/executive/Charts';
import ExecChat from '@/components/executive/ExecChat';
import { getDashboard } from '@/api/executive';

const DEFAULT_PROJECT = import.meta.env.VITE_DEFAULT_ADO_PROJECT ?? '';

const SEVERITY_RANK: Record<string, number> = {
  critical: 0,
  high: 1,
  medium: 2,
  low: 3,
};

export default function ExecutivePage() {
  const [project, setProject] = useState(DEFAULT_PROJECT);

  const dashboard = useQuery({
    queryKey: ['dashboard', project],
    queryFn: () => getDashboard(project),
    enabled: !!project,
    refetchOnWindowFocus: false,
  });

  const data = dashboard.data;

  return (
    <>
      <TopBar
        title="Executive overview"
        subtitle="Live, agent-curated leadership view of delivery, team, hours and milestones."
        persona="ExecPulse"
        right={
          <>
            {data?.generated_at && (
              <span style={{ fontSize: 12, color: 'var(--text-2)' }}>
                Updated{' '}
                {new Date(data.generated_at + 'Z').toLocaleTimeString([], {
                  hour: '2-digit',
                  minute: '2-digit',
                })}
              </span>
            )}
            <button
              className="btn"
              onClick={() => dashboard.refetch()}
              disabled={dashboard.isFetching}
            >
              <RefreshCw size={16} className={dashboard.isFetching ? 'spin' : ''} /> Refresh
            </button>
          </>
        }
      />

      <Card className="hero-gradient exec-project-card" style={{ marginBottom: 20 }}>
        <div className="exec-project-row">
          <div className="field" style={{ flex: 1, margin: 0 }}>
            <label>Azure DevOps project</label>
            <input
              className="input"
              value={project}
              placeholder="Azure DevOps project name"
              onChange={(e) => setProject(e.target.value)}
            />
          </div>
          {data && (
            <div className="exec-project-stats">
              <Stat label="Backlog" value={data.backlog.total} sub={`${data.backlog.unassigned} unassigned`} />
              <Stat label="Velocity" value={data.velocity.at(-1)?.completed ?? 0} sub="last sprint" />
              <Stat label="Risks" value={data.risks.length} sub="open bugs" />
            </div>
          )}
        </div>
      </Card>

      {dashboard.isLoading && <Spinner label="Loading dashboard…" />}
      {dashboard.isError && (
        <p style={{ color: 'var(--danger)' }}>{(dashboard.error as Error).message}</p>
      )}

      {data && (
        <>
          {/* Sprint hero */}
          <SprintHero
            sprint={data.sprint}
            hoursBurned={data.billing.sprint_completed_hours || data.billing.completed_hours}
            hoursEstimated={data.billing.sprint_estimated_hours || data.billing.total_estimated_hours}
          />

          {/* KPI strip */}
          <div style={{ marginTop: 20 }}>
            <KpiCards kpis={data.kpis} />
          </div>

          {/* Delivery analytics */}
          <SectionTitle icon={<TrendingUp size={15} />} label="Delivery analytics" />
          <div className="exec-grid-2">
            <Card title="Sprint burndown">
              <BurndownChart data={data.burndown} />
            </Card>
            <Card title="Velocity (last sprints)">
              <VelocityChart data={data.velocity} />
            </Card>
          </div>
          <div className="exec-grid-2" style={{ marginTop: 16 }}>
            <Card title="Build health & deployment trend">
              <BuildHealthCard data={data.builds} />
            </Card>
            <Card title="Work item distribution">
              <WorkflowDonut data={data.workflow} />
            </Card>
          </div>

          {/* Milestones */}
          <SectionTitle icon={<Rocket size={15} />} label="Milestones" />
          <Card>
            <MilestonesTimeline data={data.milestones} />
          </Card>

          {/* Team + billing */}
          <SectionTitle icon={<CheckCircle2 size={15} />} label="Team & billing" />
          <div className="exec-grid-2">
            <Card
              title="Team workload"
              right={
                <span style={{ fontSize: 12, color: 'var(--text-2)' }}>
                  {data.team.length} contributors
                </span>
              }
            >
              <TeamWorkload members={data.team} />
            </Card>
            <Card title="Hours & budget">
              <BillingCard data={data.billing} />
            </Card>
          </div>

          {/* Risks + upcoming */}
          <SectionTitle icon={<Boxes size={15} />} label="Risks & upcoming work" />
          <div className="exec-grid-2">
            <Card
              title="Top risks"
              right={
                <span className="badge badge-high">{data.risks.length}</span>
              }
            >
              {data.risks.length === 0 && (
                <p style={{ color: 'var(--text-2)', margin: 0 }}>No open risks 🎉</p>
              )}
              <ul className="exec-risk-list">
                {[...data.risks]
                  .sort(
                    (a, b) =>
                      (SEVERITY_RANK[a.severity] ?? 9) -
                      (SEVERITY_RANK[b.severity] ?? 9),
                  )
                  .map((r) => (
                    <li key={r.id} className="exec-risk-item">
                      <AlertTriangle size={16} color="var(--danger)" />
                      <div className="exec-risk-body">
                        <div className="exec-risk-title">{r.title}</div>
                        <div className="exec-risk-meta">
                          #{r.id}
                          {r.owner && <span> · {r.owner}</span>}
                          {r.state && <span> · {r.state}</span>}
                        </div>
                      </div>
                      <span className={`badge badge-${r.severity}`}>{r.severity}</span>
                    </li>
                  ))}
              </ul>
            </Card>
            <Card title="Upcoming work">
              <UpcomingWork items={data.upcoming} />
            </Card>
          </div>

          {/* Chat */}
          <div style={{ marginTop: 28 }}>
            <ExecChat project={project} />
          </div>
        </>
      )}
    </>
  );
}

function Stat({ label, value, sub }: { label: string; value: number | string; sub?: string }) {
  return (
    <div className="exec-project-stat">
      <div className="exec-project-stat-label">{label}</div>
      <div className="exec-project-stat-value">{value}</div>
      {sub && <div className="exec-project-stat-sub">{sub}</div>}
    </div>
  );
}

function SectionTitle({ icon, label }: { icon: React.ReactNode; label: string }) {
  return (
    <div className="exec-section-title">
      <span className="exec-section-title-icon">{icon}</span>
      <span>{label}</span>
      <span className="exec-section-title-rule" />
    </div>
  );
}

