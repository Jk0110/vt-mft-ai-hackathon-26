import { useState } from 'react';
import { useEffect } from 'react';
import { useMutation } from '@tanstack/react-query';
import { CalendarDays, ListChecks, Rocket, Save, Users } from 'lucide-react';
import TopBar from '@/components/layout/TopBar';
import Card from '@/components/common/Card';
import Spinner from '@/components/common/Spinner';
import WorkItemTable from '@/components/sprint/WorkItemTable';
import CapacityPanel from '@/components/sprint/CapacityPanel';
import CapacityConfirm from '@/components/sprint/CapacityConfirm';
import SprintCalendar from '@/components/sprint/SprintCalendar';
import {
  fetchTeamCapacity,
  generatePlan,
  listIterations,
  planCalendar,
  publishPlan,
  savePlan,
  listProjects,
  listTeams,
} from '@/api/sprint';
import type { CalendarEvent, Developer, IterationOption, SprintPlan } from '@/types';

const DEFAULT_PROJECT = import.meta.env.VITE_DEFAULT_ADO_PROJECT ?? '';

export default function SprintPage() {
  const [project, setProject] = useState(DEFAULT_PROJECT);
  const [team, setTeam] = useState('');
  const [iterationId, setIterationId] = useState('');
  const [iterationOptions, setIterationOptions] = useState<IterationOption[]>([]);
  const [sprintLength, setSprintLength] = useState(10);
  const [feature, setFeature] = useState('');

  // Projects and teams loading state
  const [projectList, setProjectList] = useState<string[]>([]);
  const [teamList, setTeamList] = useState<any[]>([]);

  // Load projects and teams on mount
  useEffect(() => {
  const loadProjects = async () => {
    try {
      const projects = await listProjects();
      const names = projects.map((p) => p.name).filter(Boolean);

      setProjectList(names);

      if (!project && names.length > 0) {
        setProject(names[0]);
      }
    } catch (err) {
      console.error('Failed to load projects:', err);
        }
      };

      loadProjects();
    }, []);

  useEffect(() => {
  if (!project) {
    setTeamList([]);
    setTeam('');
    return;
  }

  const loadTeams = async () => {
    try {
      const teams = await listTeams(project);
      setTeamList(teams);
      setTeam('');
      setIterationId('');
      setIterationOptions([]);
    } catch (err) {
      console.error('Failed to load teams:', err);
      setTeamList([]);
        }
      };

      loadTeams();
    }, [project]);

  useEffect(() => {
    if (!project || !team) {
      return;
    }

    const loadIterations = async () => {
      try {
        const options = await listIterations(project, team);
        setIterationOptions(options);
        if (options.length > 0) {
          setIterationId((current) => current || options[0].id);
        } else {
          setIterationId('');
        }
      } catch (err) {
        console.error('Failed to load iterations:', err);
        setIterationOptions([]);
        setIterationId('');
      }
    };

    loadIterations();
  }, [project, team]);

  // Capacity confirmation step state
  const [roster, setRoster] = useState<Developer[] | null>(null);
  const [rosterNotes, setRosterNotes] = useState<string[]>([]);
  const [confirmedDevs, setConfirmedDevs] = useState<Developer[]>([]);

  const [plan, setPlan] = useState<SprintPlan | null>(null);
  const [events, setEvents] = useState<CalendarEvent[]>([]);
  const [view, setView] = useState<'table' | 'calendar'>('table');
  const [publishError, setPublishError] = useState<string | null>(null);
  const [publishDone, setPublishDone] = useState(false);

  const canGenerate =
    confirmedDevs.length > 0 &&
    iterationId &&
    feature.trim().length > 0;

  const teamLookup = useMutation({
    mutationFn: () =>
      fetchTeamCapacity({
        project,
        team,
        iteration_id: iterationId,
        sprint_length_days: sprintLength,
      }),
    onSuccess: (data) => {
      setRoster(data.developers);
      setRosterNotes(data.notes);
      setConfirmedDevs(data.developers);
      setPlan(null);
      setEvents([]);
    },
  });

  const generate = useMutation({
    mutationFn: () =>
      generatePlan({
        project,
        team,
        iteration_id: iterationId || null,
        iteration_name:
          iterationOptions.find((opt) => opt.id === iterationId)?.name ?? null,
        sprint_length_days: sprintLength,
        feature_description: feature,
        developers: confirmedDevs,
      }),
    onSuccess: (p) => {
      setPlan(p);
      setEvents([]);
      setView('table');
    },
  });

  const save = useMutation({
    mutationFn: () => savePlan(plan!),
    onSuccess: (p) => setPlan(p),
  });

  const calendar = useMutation({
    mutationFn: () => planCalendar(plan!),
    onSuccess: (evts) => {
      setEvents(evts);
      setView('calendar');
    },
  });

  const publish = useMutation({
    mutationFn: () =>
      publishPlan({
        ...plan!,
        iteration_id: iterationId || plan!.iteration_id,
        iteration_name:
          iterationOptions.find((opt) => opt.id === iterationId)?.name ??
          plan!.iteration_name,
      }),
    onSuccess: (res) => {
      console.info(
        '[sprint] publish result — created:',
        res.created.length,
        'failed:',
        res.failed?.length ?? 0,
      );
      setPublishDone(true);
    },
    onError: (err: Error) => {
      setPublishError(err.message ?? 'Could not populate sprint data in Azure DevOps');
    },
  });

  const canFetchTeam = !!project && !!team && !!iterationId;
  const canPublish = !!plan;

  return (
    <>
      {publishError && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0,0,0,0.5)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 9999,
          }}
          onClick={() => setPublishError(null)}
        >
          <div
            style={{
              background: 'var(--surface-1, #1e1e2e)',
              border: '1px solid var(--danger, #f38ba8)',
              borderRadius: 8,
              padding: '28px 32px',
              maxWidth: 440,
              width: '90%',
              boxShadow: '0 8px 32px rgba(0,0,0,0.4)',
            }}
            onClick={(e) => e.stopPropagation()}
          >
            <h3
              style={{
                margin: '0 0 12px',
                color: 'var(--danger, #f38ba8)',
                fontSize: 16,
                fontWeight: 600,
              }}
            >
              Could not populate sprint data in Azure DevOps
            </h3>
            <p style={{ margin: '0 0 20px', color: 'var(--text-1)', fontSize: 13, lineHeight: 1.5 }}>
              {publishError}
            </p>
            <button
              className="btn btn-primary"
              onClick={() => setPublishError(null)}
            >
              Dismiss
            </button>
          </div>
        </div>
      )}
      {publishDone && publish.data && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0,0,0,0.5)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 9999,
          }}
          onClick={() => setPublishDone(false)}
        >
          <div
            style={{
              background: 'var(--surface-1, #1e1e2e)',
              border: '1px solid var(--success, #107c10)',
              borderRadius: 8,
              padding: '28px 32px',
              maxWidth: 460,
              width: '90%',
              boxShadow: '0 8px 32px rgba(0,0,0,0.4)',
            }}
            onClick={(e) => e.stopPropagation()}
          >
            <h3
              style={{
                margin: '0 0 12px',
                color: 'var(--success, #107c10)',
                fontSize: 16,
                fontWeight: 600,
              }}
            >
              ✅ Published to Azure DevOps
            </h3>
            <p style={{ margin: '0 0 16px', color: 'var(--text-1)', fontSize: 14, lineHeight: 1.5 }}>
              {publish.data.created.length} work item
              {publish.data.created.length === 1 ? '' : 's'} added to{' '}
              <strong>{plan?.iteration_name ?? 'the sprint'}</strong>.
            </p>
            {publish.data.failed && publish.data.failed.length > 0 && (
              <div
                style={{
                  margin: '0 0 16px',
                  padding: '10px 12px',
                  borderRadius: 6,
                  background: 'var(--warning-bg, #fff4ce)',
                  border: '1px solid var(--warning, #d83b01)',
                }}
              >
                <div style={{ color: 'var(--warning, #d83b01)', fontWeight: 600, fontSize: 13, marginBottom: 6 }}>
                  {publish.data.failed.length} item
                  {publish.data.failed.length === 1 ? '' : 's'} could not be created:
                </div>
                <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12, color: 'var(--text-1)' }}>
                  {publish.data.failed.map((f) => (
                    <li key={f.temp_id}>
                      <strong>{f.title}</strong> ({f.type}) — {f.error}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <button className="btn btn-primary" onClick={() => setPublishDone(false)}>
              Done
            </button>
          </div>
        </div>
      )}
      <TopBar
        title="Sprint planner"
        subtitle="SprintForge confirms team capacity with you, drafts a full breakdown of user stories and tasks, and pushes the result to Azure DevOps."
        persona="SprintForge"
      />

      <Card title="1 · Select project and team">
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: '1fr 1fr 1fr',
            gap: 12,
          }}
        >
          <div className="field">
            <label>Project</label>
            <select
              className="select"
              value={project}
              onChange={(e) => {
                const newProject = e.target.value;
                setProject(newProject);
                setTeam('');
                setIterationId('');
                setIterationOptions([]);
                setRoster(null);
                setPlan(null);
                setEvents([]);
              }}
            >
              <option value="">Select project</option>
              {projectList.map((proj) => (
                <option key={proj} value={proj}>
                  {proj}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Team</label>
            <select
              className="select"
              value={team}
              onChange={(e) => {
                setTeam(e.target.value);
                setIterationId('');
                setIterationOptions([]);
              }}
              disabled={!project || teamList.length === 0}
            >
              <option value="">Select team</option>
              {teamList.map((t, i) => (
                <option key={i} value={typeof t === 'string' ? t : t.name || `team-${i}`}>
                  {typeof t === 'string' ? t : t.name || `Team ${i + 1}`}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Iteration</label>
            <select
              className="select"
              value={iterationId}
              onChange={(e) => setIterationId(e.target.value)}
              disabled={iterationOptions.length === 0}
            >
              <option value="">Select iteration</option>

              {iterationOptions.map((opt) => (
                <option key={opt.id} value={opt.id}>
                  {opt.name}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Sprint length (days)</label>
            <input
              className="input"
              type="number"
              min={1}
              max={20}
              value={sprintLength}
              onChange={(e) => setSprintLength(Number(e.target.value))}
            />
          </div>
        </div>

        <button
          className="btn btn-primary"
          disabled={!canFetchTeam || teamLookup.isPending}
          onClick={() => teamLookup.mutate()}
        >
          {teamLookup.isPending ? (
            <Spinner label="Fetching team…" />
          ) : (
            <>
              <Users size={16} /> Get team capacity
            </>
          )}
        </button>
        {teamLookup.isError && (
          <p style={{ color: 'var(--danger)', fontSize: 13 }}>
            {(teamLookup.error as Error).message}
          </p>
        )}
      </Card>

      {roster && (
        <Card title="2 · Confirm capacity" style={{ marginTop: 24, marginBottom: 24 }}>
          <CapacityConfirm
            developers={roster}
            notes={rosterNotes}
            onChange={setConfirmedDevs}
          />
        </Card>
      )}

      {roster && (
        <Card title="3 · Sprint details" style={{ marginTop: 24, marginBottom: 24 }}>
          <div className="field">
            <label>Sprint goal / feature description</label>
            <textarea
              className="input"
              rows={4}
              placeholder="Describe what this sprint should deliver — goals, key features, context, constraints…"
              value={feature}
              onChange={(e) => setFeature(e.target.value)}
              style={{ resize: 'vertical' }}
            />
          </div>
          <button
            className="btn btn-primary"
            style={{ marginTop: 12 }}
            onClick={() => generate.mutate()}
            disabled={!canGenerate || generate.isPending}
          >
            {generate.isPending ? 'Generating plan…' : 'Generate sprint plan'}
          </button>
          {generate.isError && (
            <p style={{ color: 'var(--danger)', fontSize: 13, marginTop: 12 }}>
              {(generate.error as Error).message}
            </p>
          )}
        </Card>
      )}

      {plan && (
        <>
          <Card title="4 · Team load" style={{ marginBottom: 24 }}>
            <CapacityPanel plan={plan} />
          </Card>

          <Card
            title="5 · Sprint plan"
            right={
              <div style={{ display: 'flex', gap: 8 }}>
                <button
                  className="btn"
                  onClick={() =>
                    setView(view === 'table' ? 'calendar' : 'table')
                  }
                >
                  {view === 'table' ? (
                    <>
                      <CalendarDays size={16} /> Calendar view
                    </>
                  ) : (
                    <>
                      <ListChecks size={16} /> Table view
                    </>
                  )}
                </button>
                <button
                  className="btn"
                  disabled={save.isPending}
                  onClick={() => save.mutate()}
                >
                  {save.isPending ? <Spinner /> : <><Save size={16} /> Save edits</>}
                </button>
                <button
                  className="btn"
                  disabled={calendar.isPending}
                  onClick={() => calendar.mutate()}
                >
                  {calendar.isPending ? <Spinner /> : 'Recalculate calendar'}
                </button>
                <button
                  className="btn btn-primary"
                  disabled={!canPublish || publish.isPending}
                  onClick={() => publish.mutate()}
                >
                  {publish.isPending ? (
                    <Spinner label="Publishing…" />
                  ) : (
                    <><Rocket size={16} /> Publish to Azure DevOps</>
                  )}
                </button>
              </div>
            }
          >
            {plan.summary && (
              <p style={{ color: 'var(--text-1)', marginTop: 0 }}>{plan.summary}</p>
            )}
            {view === 'table' ? (
              <WorkItemTable plan={plan} onChange={setPlan} />
            ) : (
              <SprintCalendar
                events={events}
                plan={plan}
                onChangePlan={setPlan}
              />
            )}
            {publish.data && (
              <div
                style={{
                  marginTop: 16,
                  color: 'var(--success)',
                  fontSize: 13,
                }}
              >
                ✅ Published {publish.data.created.length} work item
                {publish.data.created.length === 1 ? '' : 's'} to Azure DevOps
                {publish.data.failed && publish.data.failed.length > 0
                  ? ` · ${publish.data.failed.length} failed`
                  : ''}
                .
              </div>
            )}

          </Card>
        </>
      )}

      {/* {!roster && !teamLookup.isPending && (
        <Card style={{ marginBottom: 24 }}>
          <div style={{ padding: '24px 0', color: 'var(--text-2)', textAlign: 'center' }}>
            <Sparkles size={20} style={{ marginBottom: 8 }} />
            <div>Fill in the project, team and feature above, then click <strong>Fetch team &amp; capacity</strong> to begin.</div>
          </div>
        </Card>
      )} */}
    </>
  );
}

