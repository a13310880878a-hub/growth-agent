"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowDownRight, ArrowUpRight, Check, CircleDollarSign, Sparkles, UsersRound } from "lucide-react";
import { DataSource } from "../../components/data-source";
import { MetricChart } from "../../components/metric-chart";
import { Badge, Card, CardHeader, EmptyState, PageTitle, Progress } from "../../components/ui";
import { getDashboardMetrics, getDashboardOkr, getDashboardOverview, getDashboardTenants, getSkills } from "../../lib/api";

function MetricCard({ label, value, suffix, note, favorable = true, icon: Icon, accent }) {
  const Trend = favorable ? ArrowUpRight : ArrowDownRight;
  return <Card className="p-5"><div className="flex items-start justify-between"><div><p className="text-xs font-medium text-muted">{label}</p><div className="mt-3 flex items-baseline gap-1"><strong className="text-[27px] font-semibold tracking-[-.05em]">{value}</strong><span className="text-xs text-muted">{suffix}</span></div></div><span className={`grid h-9 w-9 place-items-center rounded-xl ${accent}`}><Icon size={17} /></span></div><div className="mt-4 flex items-center gap-1 text-[10px] text-muted"><Trend size={13} className={favorable ? "text-brand" : "text-amber-text"} />{note}</div></Card>;
}

function rangeChange(points, key, lowerIsBetter = false) {
  const usable = points.filter((point) => typeof point[key] === "number");
  if (usable.length < 2) return { label: "区间数据不足", favorable: true };
  const first = usable[0][key];
  const last = usable[usable.length - 1][key];
  if (!first) return { label: "无可比较基准", favorable: true };
  const change = ((last - first) / Math.abs(first)) * 100;
  const favorable = lowerIsBetter ? change < 0 : change > 0;
  return { label: `较区间起点 ${change > 0 ? "+" : ""}${change.toFixed(1)}%`, favorable };
}

export default function DashboardPage() {
  const [range, setRange] = useState("last_7_days");
  const [tenantOverride, setTenantOverride] = useState("");
  const overview = useQuery({ queryKey: ["overview"], queryFn: getDashboardOverview });
  const tenants = useQuery({ queryKey: ["dashboard-tenants"], queryFn: getDashboardTenants });
  const defaultTenant = tenants.data?.data.tenants.find((tenant) => tenant.metric_snapshot_count > 0) || tenants.data?.data.tenants[0];
  const tenantId = Number(tenantOverride) || defaultTenant?.tenant_id || 1;
  const metrics = useQuery({ queryKey: ["metrics", tenantId, range], queryFn: () => getDashboardMetrics(tenantId, range) });
  const okr = useQuery({ queryKey: ["okr"], queryFn: getDashboardOkr });
  const skills = useQuery({ queryKey: ["skills"], queryFn: getSkills });
  const results = [overview.data, tenants.data, metrics.data, okr.data, skills.data].filter(Boolean);
  const hasApi = results.some((result) => result.source === "api" || result.source === "mixed");
  const hasMock = results.some((result) => result.source === "mock" || result.source === "mixed");
  const source = hasApi && hasMock ? "mixed" : hasMock ? "mock" : "api";
  const fallbackReason = results.map((result) => result.fallback_reason).filter(Boolean).join(" · ");
  const points = metrics.data?.data.trend || [];
  const latest = points.at(-1);
  const cpiChange = useMemo(() => rangeChange(points, "cpi", true), [points]);
  const cvrChange = useMemo(() => rangeChange(points, "cvr"), [points]);
  const roiChange = useMemo(() => rangeChange(points, "roi"), [points]);
  const available = skills.data?.data.filter((skill) => skill.available).length || 0;
  const rangeLabel = range === "last_30_days" ? "最近 30 天" : "最近 7 天";

  return <>
    <PageTitle eyebrow="Overview" title="增长看板" description="追踪素材、投放和创作者合作的关键表现，让每一步优化都有据可依。" action={<div className="flex items-center gap-2"><DataSource source={source} reason={fallbackReason} /><select aria-label="选择租户" value={tenantId} onChange={(event) => setTenantOverride(event.target.value)} className="max-w-48 rounded-xl border border-line bg-white px-3 py-2 text-xs outline-none">{(tenants.data?.data.tenants || []).map((tenant) => <option key={tenant.tenant_id} value={tenant.tenant_id}>{tenant.name} · {tenant.metric_snapshot_count} 条指标</option>)}</select><select aria-label="选择日期区间" value={range} onChange={(event) => setRange(event.target.value)} className="rounded-xl border border-line bg-white px-3 py-2 text-xs outline-none"><option value="last_7_days">最近 7 天</option><option value="last_30_days">最近 30 天</option></select></div>} />
    <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <MetricCard label="试点客户" value={overview.data?.data.pilot_customer_count ?? "—"} suffix="家" note="当前激活的试点客户" icon={UsersRound} accent="bg-[#e6f4ef] text-brand" />
      <MetricCard label="Skill 可用率" value={overview.data ? `${Math.round(overview.data.data.skill_availability_rate * 100)}%` : "—"} suffix={`${available}/5`} note="按后端模块注册状态统计" icon={Sparkles} accent="bg-[#f0ecfb] text-[#785db5]" />
      <MetricCard label="人工采纳率" value={overview.data ? `${Math.round(overview.data.data.human_adoption_rate * 100)}%` : "—"} suffix="" note={`${overview.data?.data.review_count ?? 0} 条审核记录`} icon={Check} accent="bg-[#edf3ff] text-[#4b73bc]" />
      <MetricCard label="平均 CPI" value={latest?.cpi?.toFixed(2) ?? "—"} suffix="USD" note={cpiChange.label} favorable={cpiChange.favorable} icon={CircleDollarSign} accent="bg-[#fff4df] text-[#b57d19]" />
    </div>
    <div className="grid gap-4 xl:grid-cols-[1.65fr_1fr]">
      <Card><CardHeader title="增长趋势" description={`CPI、CVR 与 ROI · ${rangeLabel}`} action={<span className="rounded-lg border border-line px-2.5 py-1.5 text-[10px] text-muted">按日</span>} />{points.length ? <MetricChart data={points} /> : <EmptyState title="区间内暂无指标快照" detail="归因数据回收后，趋势会显示在这里。" />}</Card>
      <Card><CardHeader title="OKR 进度" description="当前试点季度目标" action={<Badge tone="green">进行中</Badge>} /><div className="space-y-5 px-5 pb-6 pt-5 md:px-6">{(okr.data?.data.okrs || []).map((goal) => <div key={goal.key}><div className="mb-2.5 flex items-center justify-between gap-3"><div><p className="text-xs font-semibold">{goal.name}</p><p className="mt-1 text-[10px] text-muted">当前 {goal.current} · 目标 {goal.target}</p></div><span className="text-xs font-semibold text-brand">{Math.round(goal.progress * 100)}%</span></div><Progress value={goal.progress * 100} /></div>)}</div></Card>
    </div>
    <div className="mt-4 grid gap-4 xl:grid-cols-[1fr_1.65fr]">
      <Card><CardHeader title="Skill 状态" description="模块注册状态与评测摘要" action={<a href="/skills" className="text-[11px] font-semibold text-brand">全部 Skills →</a>} /><div className="divide-y divide-line px-5 pb-2 pt-3 md:px-6">{(skills.data?.data || []).slice(0, 4).map((skill) => <div key={skill.name} className="flex items-center gap-3 py-3"><span className={`h-2 w-2 rounded-full ${skill.available ? "bg-brand" : "bg-[#c6ceca]"}`} /><div className="min-w-0 flex-1"><p className="text-xs font-semibold">{skill.label}</p><p className="mt-1 truncate text-[10px] text-muted">{skill.name}</p></div><Badge tone={skill.available ? "green" : "gray"}>{skill.available ? `${Math.round(skill.task_success * 100)}% 成功` : "未接入"}</Badge></div>)}</div></Card>
      <Card><CardHeader title="区间表现" description={`最新值与所选区间首个有效值比较 · ${rangeLabel}`} /><div className="grid gap-3 px-5 pb-5 pt-4 sm:grid-cols-3 md:px-6"><div className="rounded-xl bg-[#f7faf8] p-4"><p className="text-[10px] text-muted">CVR 转化率</p><p className="mt-2 text-xl font-semibold">{latest?.cvr != null ? `${(latest.cvr * 100).toFixed(1)}%` : "—"}</p><p className={`mt-1 text-[10px] ${cvrChange.favorable ? "text-brand" : "text-amber-text"}`}>{cvrChange.label}</p></div><div className="rounded-xl bg-[#f7faf8] p-4"><p className="text-[10px] text-muted">ROI 回报</p><p className="mt-2 text-xl font-semibold">{latest?.roi?.toFixed(2) ?? "—"}x</p><p className={`mt-1 text-[10px] ${roiChange.favorable ? "text-brand" : "text-amber-text"}`}>{roiChange.label}</p></div><div className="rounded-xl bg-[#f7faf8] p-4"><p className="text-[10px] text-muted">D1 次日留存</p><p className="mt-2 text-xl font-semibold">{latest?.retention_d1 != null ? `${(latest.retention_d1 * 100).toFixed(1)}%` : "—"}</p><p className="mt-1 text-[10px] text-muted">按日回收指标</p></div></div></Card>
    </div>
    <p className="mt-5 text-[10px] text-muted">未接入的评测分数仍使用标注的 mock 数据；看板指标按租户 #{tenantId} 查询。</p>
  </>;
}
