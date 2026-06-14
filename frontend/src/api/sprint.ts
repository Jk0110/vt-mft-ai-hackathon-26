import { api } from './client';
import type {
  CalendarEvent,
  FailedWorkItem,
  IterationOption,
  PublishedWorkItem,
  SprintPlan,
  TeamRosterResponse,
  Developer,
} from '@/types';

export interface ProjectsTeamsIterationsResponse {
  projectsDict: Record<string, any[]>;
  iterationOptions: IterationOption[];
}

export async function listProjects(): Promise<{ id?: string; name: string }[]> {
  const { data } = await api.get<{ id?: string; name: string }[]>(`/api/sprint/projects`);
  return data;
}

export async function listTeams(project: string): Promise<any[]> {
  const { data } = await api.get<any[]>(`/api/sprint/teams`, {
    params: { project },
  });
  return data;
}

export async function listIterations(
  project: string,
  team: string,
): Promise<IterationOption[]> {
  const { data } = await api.post<Record<string, string>>(`/api/sprint/iterations`, null, {
    params: { project, team },
  });

  return Object.entries(data).map(([name, id]) => ({
    id,
    name,
    path: name,
  }));
}

export async function fetchTeamCapacity(input: {
  project: string;
  team: string;
  iteration_id: string;
  sprint_length_days: number;
}): Promise<TeamRosterResponse> {
  const { data } = await api.post<TeamRosterResponse>(`/api/sprint/team_capacity`, input);
  return data;
}

export async function generatePlan(input: {
  project: string;
  team: string;
  iteration_id?: string | null;
  iteration_name?: string | null;
  sprint_length_days: number;
  feature_description: string;
  target_team_members?: string[];
  developers?: Developer[];
}): Promise<SprintPlan> {
  const { data } = await api.post<SprintPlan>(`/api/sprint/generate_sprint_plan`, input);
  return data;
}

export async function savePlan(plan: SprintPlan): Promise<SprintPlan> {
  const { data } = await api.put<SprintPlan>(`/api/sprint/plan`, plan);
  return data;
}

export async function planCalendar(
  plan: SprintPlan,
  start?: string,
): Promise<CalendarEvent[]> {
  const { data } = await api.post<CalendarEvent[]>(
    `/api/sprint/plan/calendar`,
    plan,
    { params: start ? { start } : undefined },
  );
  return data;
}

export async function publishPlan(plan: SprintPlan): Promise<{
  plan_id: string;
  created: PublishedWorkItem[];
  failed: FailedWorkItem[];
}> {
  const { data } = await api.post(`/api/sprint/publish`, {
    plan,
    create_in_azure_devops: true,
  });
  return data;
}
