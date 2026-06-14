export type Severity = 'low' | 'medium' | 'high' | 'critical';

export type Provider = 'azure' | 'github';

export interface Citation {
  title: string;
  url: string;
}

export interface BestPracticeFinding {
  file: string;
  line: number | null;
  rule: string;
  severity: Severity;
  message: string;
  suggestion: string | null;
  citations: Citation[];
}

export interface ReviewResponse {
  branch: string;
  summary: string;
  findings: BestPracticeFinding[];
}

export interface SecurityFinding {
  file: string;
  line: number;
  category: string;
  severity: Severity;
  masked_value: string;
  remediation: string;
  scan_type?: string; // "secret" | "code" | "dependency"
  cwe?: string | null;
  description?: string | null;
}

export interface SecurityScanResponse {
  branch: string;
  findings: SecurityFinding[];
}

export interface PullRequest {
  id: number;
  title: string;
  source_branch: string;
  target_branch: string;
  author: string;
  status: string;
  url: string;
}

export interface PrReviewResponse {
  pr_id: number;
  review: ReviewResponse;
  security: SecurityScanResponse;
  comment_markdown: string;
  comment_posted: boolean;
  comment_url?: string | null;
  comment_error?: string | null;
}

export interface WikifyResponse {
  branch: string;
  markdown: string;
  published_url: string | null;
  publish_error?: string | null;
}

export interface WikiPublishResponse {
  published_url: string | null;
  wiki_identifier: string;
  page_path: string;
  action: 'created' | 'updated';
}

export type WorkItemType = 'Epic' | 'Feature' | 'User Story' | 'Task' | 'Bug';

export interface Developer {
  id: string;
  display_name: string;
  email: string;
  skills: string[];
  available_hours: number;
}

export interface WorkItemDraft {
  temp_id: string;
  type: WorkItemType;
  title: string;
  description: string;
  parent_temp_id: string | null;
  assigned_to: string | null;
  estimate_hours: number;
  priority: number;
  start_date: string | null;
  end_date: string | null;
  tags: string[];
}

export interface SprintPlan {
  plan_id: string;
  project: string;
  team: string;
  iteration_id: string | null;
  iteration_name: string | null;
  sprint_length_days: number;
  developers: Developer[];
  work_items: WorkItemDraft[];
  summary: string;
}

export interface CalendarEvent {
  title: string;
  start: string;
  end: string;
  assignee: string | null;
  work_item_temp_id: string | null;
  color: string | null;
  estimate_hours: number;
  work_item_type: WorkItemType | null;
  parent_title: string | null;
}

export interface TeamRosterResponse {
  developers: Developer[];
  notes: string[];
}

export interface IterationOption {
  id: string;
  name: string;
  path: string;
}

export interface PublishedWorkItem {
  temp_id: string;
  azure_devops_id: number;
  url: string;
}

export interface FailedWorkItem {
  temp_id: string;
  type: string;
  title: string;
  error: string;
}

export interface KPI {
  label: string;
  value: number | string;
  unit?: string | null;
  trend?: number | null;
  status?: string | null;
  hint?: string | null;
  icon?: string | null;
}

export interface BurndownPoint {
  day: string;
  remaining: number;
  ideal: number;
}

export interface WorkflowBucket {
  state: string;
  count: number;
}

export interface RiskItem {
  id: string;
  title: string;
  severity: string;
  owner?: string | null;
  type?: string | null;
  state?: string | null;
}

export interface SprintSnapshot {
  name?: string | null;
  path?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  days_remaining?: number | null;
  progress_pct: number;
  planned_items: number;
  completed_items: number;
  in_progress_items: number;
  blocked_items: number;
  at_risk: boolean;
  health: string;
  summary?: string | null;
}

export interface VelocityPoint {
  sprint: string;
  planned: number;
  completed: number;
}

export interface BuildPoint {
  date: string;
  succeeded: number;
  failed: number;
}

export interface BuildHealth {
  total: number;
  succeeded: number;
  failed: number;
  running: number;
  success_rate_pct: number;
  last_24h: number;
  avg_duration_min?: number | null;
  trend: BuildPoint[];
}

export interface TeamMember {
  display_name: string;
  active_items: number;
  completed_items: number;
  bugs: number;
  hours_remaining: number;
  hours_completed: number;
  capacity_hours: number;
  utilization_pct: number;
}

export interface Milestone {
  id: string;
  title: string;
  type: string;
  state: string;
  owner?: string | null;
  due_date?: string | null;
  progress_pct: number;
  children_total: number;
  children_done: number;
}

export interface MilestoneSummary {
  delivered: Milestone[];
  upcoming: Milestone[];
  in_flight: Milestone[];
}

export interface BillingSummary {
  total_estimated_hours: number;
  completed_hours: number;
  remaining_hours: number;
  capacity_hours: number;
  burn_pct: number;
  over_budget: boolean;
  sprint_estimated_hours: number;
  sprint_completed_hours: number;
}

export interface BacklogSummary {
  total: number;
  by_type: Record<string, number>;
  unassigned: number;
  high_priority: number;
}

export interface UpcomingItem {
  id: string;
  title: string;
  type: string;
  state: string;
  owner?: string | null;
  iteration?: string | null;
  priority?: number | null;
  estimate_hours?: number | null;
}

export interface ExecutiveDashboard {
  project: string;
  generated_at?: string | null;
  kpis: KPI[];
  sprint: SprintSnapshot;
  burndown: BurndownPoint[];
  workflow: WorkflowBucket[];
  velocity: VelocityPoint[];
  builds: BuildHealth;
  risks: RiskItem[];
  milestones: MilestoneSummary;
  team: TeamMember[];
  billing: BillingSummary;
  backlog: BacklogSummary;
  upcoming: UpcomingItem[];
  recent_builds: Record<string, unknown>[];
}

export interface ChatTurn {
  role: 'user' | 'assistant' | 'system';
  content: string;
}

export interface ExecChatResponse {
  answer: string;
  citations: string[];
}
