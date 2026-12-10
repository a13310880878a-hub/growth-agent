export type DataSource = "api" | "mock" | "mixed";
export type Result<T> = { data: T; source: DataSource; fallback_reason?: string };

export type DashboardOverview = {
  pilot_customer_count: number;
  skill_availability_rate: number;
  skills_available: number;
  skills_required: number;
  human_adoption_rate: number;
  review_count: number;
  skill_status: Record<string, boolean>;
};
export type TenantOption = {
  tenant_id: number;
  name: string;
  plan_type: string;
  metric_snapshot_count: number;
};

export type MetricPoint = {
  date: string;
  cpi: number | null;
  cvr: number | null;
  roi: number | null;
  retention_d1: number | null;
  snapshot_count?: number;
};
export type DashboardMetrics = {
  tenant_id: number;
  date_range: { start_date: string; end_date: string };
  trend: MetricPoint[];
};
export type OkrGoal = { key: string; name: string; current: number; target: number; progress: number };
export type DashboardOkr = { okrs: OkrGoal[] };

export type Badcase = {
  id: number;
  tenant_id: number;
  skill_name: string | null;
  error_type: string;
  raw_input: Record<string, unknown>;
  expected_output: Record<string, unknown>;
  reproduction_status: string;
  created_at: string | null;
};
export type BadcaseList = { badcases: Badcase[] };

export type WorkflowState = {
  messages?: unknown[];
  task_context?: Record<string, unknown>;
  node_status?: Record<string, string>;
  artifacts?: Record<string, any>;
  hitl_pending?: Record<string, any> | null;
  node_metrics?: Record<string, { duration_ms?: number; token_count?: number; status?: string }>;
  [key: string]: any;
};
export type Workflow = {
  run_id: string;
  tenant_id: number;
  graph_name: string;
  status: string;
  current_node: string | null;
  state: WorkflowState;
  pending_interrupt?: Record<string, any> | null;
  created_at?: string;
};
export type Creator = {
  id: number;
  handle: string;
  platform: string;
  followers: number;
  tier: string;
  language: string;
  market: string | null;
  score: number | null;
  status: string;
  engagement: number | null;
};
export type SkillSummary = {
  name: string;
  label: string;
  available: boolean;
  task_success: number;
  schema_compliance: number;
  factuality: number;
  human_adoption: number;
  latency_ms: number;
  token_cost: number;
  prompt_version: string;
};
