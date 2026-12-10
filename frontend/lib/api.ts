import type {
  BadcaseList,
  Creator,
  DashboardMetrics,
  DashboardOkr,
  DashboardOverview,
  Result,
  SkillSummary,
  TenantOption,
  Workflow,
} from "./types";

// Calls go through a Next.js rewrite so the browser stays same-origin while
// the Next server can reach either localhost or the Compose backend service.
const API_BASE = "";
const apiKey = () => typeof window === "undefined" ? "" : window.localStorage.getItem("growth_agent_api_key") || "";
const authHeaders = () => {
  if (typeof window === "undefined") return {};
  const token = window.localStorage.getItem("growth_agent_token");
  if (token) return { Authorization: `Bearer ${token}` };
  return apiKey() ? { "X-API-Key": apiKey() } : {};
};
const today = new Date();
const day = (offset: number) => {
  const date = new Date(today);
  date.setDate(today.getDate() - offset);
  return date.toISOString().slice(0, 10);
};

export const mockOverview: DashboardOverview = {
  pilot_customer_count: 3,
  skill_availability_rate: 0.6,
  skills_available: 3,
  skills_required: 5,
  human_adoption_rate: 0.82,
  review_count: 34,
  skill_status: {
    material_generate: true,
    ab_test_planner: true,
    attribution: true,
    creator_review: false,
    settlement: false,
  },
};

function createMockMetrics(days: number): DashboardMetrics {
  return {
    tenant_id: 1,
    date_range: { start_date: day(days - 1), end_date: day(0) },
    trend: Array.from({ length: days }, (_, index) => ({
      date: day(days - 1 - index),
      cpi: 3.72 - index * 0.025 + (index % 3) * 0.04,
      cvr: 0.031 + index * 0.00025,
      roi: 1.32 + index * 0.014,
      retention_d1: 0.22 + index * 0.0015,
      snapshot_count: 18 + index,
    })),
  };
}

export const mockMetrics = createMockMetrics(7);

export const mockOkr: DashboardOkr = {
  okrs: [
    { key: "closed_loop_efficiency", name: "闭环效率", current: 0.72, target: 0.8, progress: 0.9 },
    { key: "growth_effect", name: "增长效果", current: 1.37, target: 1.5, progress: 0.91 },
    { key: "creator_ecosystem", name: "创作者生态", current: 76, target: 100, progress: 0.76 },
    { key: "monetization_conversion", name: "商业化转化", current: 0.31, target: 0.4, progress: 0.78 },
  ],
};

export const mockBadcases: BadcaseList = {
  badcases: [
    { id: 101, tenant_id: 1, skill_name: "material_generate", error_type: "UnsupportedClaim", raw_input: { market: "Japan", language: "Japanese" }, expected_output: { note: "Avoid unsupported performance claims" }, reproduction_status: "reproduced", created_at: new Date().toISOString() },
    { id: 102, tenant_id: 1, skill_name: "ab_test_planner", error_type: "BudgetConservationError", raw_input: { budget: 1000, groups: 3 }, expected_output: { total: 1000 }, reproduction_status: "new", created_at: new Date(Date.now() - 3600_000).toISOString() },
    { id: 103, tenant_id: 2, skill_name: "attribution", error_type: "MetricGap", raw_input: { platform: "Meta", cpi: null }, expected_output: { recommendation: "hold" }, reproduction_status: "in_progress", created_at: new Date(Date.now() - 86_400_000).toISOString() },
  ],
};

export const mockCreators: Creator[] = [
  { id: 1, handle: "@tokyo_daily", platform: "TikTok", followers: 128000, tier: "T2", language: "Japanese", market: "Japan", score: 92, status: "已合作", engagement: 5.8 },
  { id: 2, handle: "@mika_creates", platform: "Instagram", followers: 84200, tier: "T2", language: "Japanese", market: "Japan", score: 88, status: "待审核", engagement: 6.4 },
  { id: 3, handle: "@lifestyle_amy", platform: "TikTok", followers: 45200, tier: "T3", language: "English", market: "US", score: 84, status: "可合作", engagement: 4.9 },
  { id: 4, handle: "@seoul.with.me", platform: "YouTube", followers: 215000, tier: "T1", language: "Korean", market: "Korea", score: 91, status: "待审核", engagement: 5.2 },
  { id: 5, handle: "@hana_review", platform: "TikTok", followers: 32800, tier: "T3", language: "Japanese", market: "Japan", score: 78, status: "可合作", engagement: 3.9 },
];

export const mockSkills: SkillSummary[] = [
  { name: "material_generate", label: "素材生成", available: true, task_success: 0.91, schema_compliance: 0.98, factuality: 0.94, human_adoption: 0.84, latency_ms: 1840, token_cost: 0.0042, prompt_version: "v2" },
  { name: "ab_test_planner", label: "A/B 测试排期", available: true, task_success: 0.96, schema_compliance: 1, factuality: 0.97, human_adoption: 0.89, latency_ms: 32, token_cost: 0, prompt_version: "v1" },
  { name: "attribution", label: "数据归因", available: true, task_success: 0.88, schema_compliance: 1, factuality: 0.92, human_adoption: 0.81, latency_ms: 46, token_cost: 0, prompt_version: "v1" },
  { name: "creator_review", label: "达人审核", available: false, task_success: 0.86, schema_compliance: 0.94, factuality: 0.93, human_adoption: 0.82, latency_ms: 1200, token_cost: 0.0021, prompt_version: "mock" },
  { name: "settlement", label: "结算清单", available: false, task_success: 0.89, schema_compliance: 0.97, factuality: 0.95, human_adoption: 0.87, latency_ms: 670, token_cost: 0.0012, prompt_version: "mock" },
];

export function mockWorkflow(runId = "wf-2026-1207-01"): Workflow {
  const nodeStatus = { material_generate: "completed", hitl_creative_review: "waiting_for_human", ab_test_plan: "pending", data_collect: "pending", hitl_budget_adjust: "pending", creator_review: "pending", settlement: "pending", report: "pending" };
  return {
    run_id: runId,
    tenant_id: 1,
    graph_name: "material_growth_loop",
    status: "waiting_for_human",
    current_node: "hitl_creative_review",
    pending_interrupt: { node: "hitl_creative_review", prompt: "Review generated creative: approve, reject, or edit the creative." },
    created_at: new Date(Date.now() - 18 * 60_000).toISOString(),
    state: {
      node_status: nodeStatus,
      node_metrics: { material_generate: { duration_ms: 1840, token_count: 1190, status: "completed" } },
      artifacts: {
        material_generate: {
          variants: [
            { creative_id: "cr-7201", hook: "轻巧便携，随时开启一天", copy: "从通勤到周末，轻松带上它。", script: "展示产品放进随身包，切到城市出行场景。", storyboard: [{ scene: "出门前拿起产品", duration: 3 }, { scene: "街头使用特写", duration: 5 }] },
            { creative_id: "cr-7202", hook: "把日常收纳变简单", copy: "为每天的出行留一点轻松。", script: "以桌面整理开场，展示收纳和随身携带。", storyboard: [{ scene: "桌面收纳", duration: 4 }, { scene: "随身携带", duration: 4 }] },
            { creative_id: "cr-7203", hook: "轻装出发，发现城市", copy: "轻巧设计，陪你探索每段日常。", script: "以城市步行为背景呈现产品使用方式。", storyboard: [{ scene: "城市街道", duration: 4 }, { scene: "产品细节", duration: 4 }] },
          ],
        },
      },
    },
  };
}

async function request<T>(path: string, fallback: T, init?: RequestInit): Promise<Result<T>> {
  try {
    const response = await fetch(`${API_BASE}${path}`, { ...init, headers: { "Content-Type": "application/json", ...authHeaders(), ...(init?.headers || {}) }, cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status} ${response.statusText}`);
    return { data: (await response.json()) as T, source: "api" };
  } catch (error) {
    const reason = error instanceof Error ? error.message : "API request failed";
    return { data: fallback, source: "mock", fallback_reason: reason };
  }
}

export const getDashboardOverview = () => request<DashboardOverview>("/api/dashboard/overview", mockOverview);
export const getDashboardTenants = () => request<{ tenants: TenantOption[] }>("/api/dashboard/tenants", { tenants: [{ tenant_id: 1, name: "Demo Tenant", plan_type: "trial", metric_snapshot_count: 0 }] });
async function currentTenantId(fallback = 1) {
  const result = await request<{ tenant_id: number }>("/api/session", { tenant_id: fallback });
  return result.source === "api" ? result.data.tenant_id : fallback;
}
export const getDashboardMetrics = (tenantId = 1, range = "last_7_days") => {
  const days = range === "last_30_days" ? 30 : range === "last_90_days" ? 90 : 7;
  return request<DashboardMetrics>(`/api/dashboard/metrics?tenant_id=${tenantId}&date_range=${encodeURIComponent(range)}`, createMockMetrics(days));
};
export const getDashboardOkr = () => request<DashboardOkr>("/api/dashboard/okr", mockOkr);
export const getBadcases = (tenantId?: number) => request<BadcaseList>(`/api/dashboard/badcases${tenantId ? `?tenant_id=${tenantId}` : ""}`, mockBadcases);

export async function getWorkflows(): Promise<Result<Workflow[]>> {
  const mockList = [mockWorkflow("wf-2026-1207-01"), { ...mockWorkflow("wf-2026-1206-02"), status: "completed", current_node: "report", pending_interrupt: null, state: { ...mockWorkflow().state, node_status: Object.fromEntries(Object.keys(mockWorkflow().state.node_status || {}).map((key) => [key, "completed"])) } }, { ...mockWorkflow("wf-2026-1205-03"), status: "running", current_node: "data_collect", pending_interrupt: null }];
  const tenantId = await currentTenantId();
  const result = await request<{ workflows: Workflow[] }>(`/api/workflows?tenant_id=${tenantId}&limit=50`, { workflows: mockList });
  return { ...result, data: result.data.workflows };
}
export const startWorkflow = async (tenantId?: number, taskContext: Record<string, unknown> = {}) => {
  const resolvedTenantId = tenantId ?? await currentTenantId();
  return request<Workflow>("/api/workflows", mockWorkflow(`mock-${Date.now()}`), { method: "POST", body: JSON.stringify({ tenant_id: resolvedTenantId, task_context: taskContext }) });
};
export async function assistBrief(brief: Record<string, unknown>) {
  const response = await fetch(`${API_BASE}/api/briefs/assist`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(brief),
    cache: "no-store",
  });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try { detail = (await response.json()).detail || detail; } catch {}
    throw new Error(detail);
  }
  return await response.json() as {
    creator_profile: string[];
    content_directions: string[];
    deliverables: string[];
    success_metrics: string[];
    compliance_checklist: string[];
    questions_for_customer: string[];
  };
}
export async function importBrief({ text, file }: { text: string; file?: File | null }) {
  const form = new FormData();
  if (text.trim()) form.set("text", text);
  if (file) form.set("file", file);
  const response = await fetch(`${API_BASE}/api/briefs/import`, {
    method: "POST",
    headers: authHeaders(),
    body: form,
    cache: "no-store",
  });
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try { detail = (await response.json()).detail || detail; } catch {}
    throw new Error(detail);
  }
  return await response.json() as Record<string, any>;
}
export const getWorkflow = (runId: string) => request<Workflow>(`/api/workflows/${encodeURIComponent(runId)}`, mockWorkflow(runId));
export async function resumeWorkflow(runId: string, action: "approve" | "reject" | "edit", payload: Record<string, unknown>) {
  if (!/^\d+$/.test(runId)) return { data: mockWorkflow(runId), source: "mock" as const };
  const response = await fetch(`${API_BASE}/api/workflows/${encodeURIComponent(runId)}/resume`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ action, payload }),
    cache: "no-store",
  });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(`审核提交失败 (${response.status})：${detail.slice(0, 240)}`);
  }
  return { data: (await response.json()) as Workflow, source: "api" as const };
}
export async function getSkills() {
  const overview = await getDashboardOverview();
  return { data: mockSkills.map((skill) => ({ ...skill, available: overview.data.skill_status[skill.name] ?? skill.available })), source: overview.source === "api" ? "mixed" : "mock", fallback_reason: overview.fallback_reason } as Result<SkillSummary[]>;
}
export async function getCreators(tenantId = 1, tier?: string): Promise<Result<Creator[]>> {
  tenantId = await currentTenantId(tenantId);
  const tierFilter = tier && tier !== "all" ? `&tier=${encodeURIComponent(tier)}` : "";
  return request<{ creators: Creator[] }>(`/api/dashboard/creators?tenant_id=${tenantId}&limit=100${tierFilter}`, { creators: tier && tier !== "all" ? mockCreators.filter((creator) => creator.tier === tier) : mockCreators }).then((result) => ({ ...result, data: result.data.creators }));
}
