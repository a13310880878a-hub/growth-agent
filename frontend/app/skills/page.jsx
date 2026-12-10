"use client";

import { useQuery } from "@tanstack/react-query";
import { Activity, ArrowUpRight, Bot, Braces, CircleDollarSign, Gauge, ShieldCheck, Sparkles } from "lucide-react";
import { DataSource } from "../../components/data-source";
import { Badge, Card, CardHeader, PageTitle, Progress } from "../../components/ui";
import { getSkills } from "../../lib/api";

const measures = [
  { key: "task_success", label: "任务成功", Icon: CheckIcon },
  { key: "schema_compliance", label: "结构合规", Icon: Braces },
  { key: "factuality", label: "事实准确", Icon: ShieldCheck },
  { key: "human_adoption", label: "人工采纳", Icon: Sparkles },
];
function CheckIcon(props) { return <Activity {...props} />; }

export default function SkillsPage() {
  const query = useQuery({ queryKey: ["skills"], queryFn: getSkills });
  const skills = query.data?.data || [];
  return <>
    <PageTitle eyebrow="Capability center" title="Skill 能力" description="查看五个核心 Skill 的接入状态、评测表现和运行成本。" action={<DataSource source={query.data?.source || "mock"} reason={query.data?.fallback_reason} />} />
    <div className="mb-5 grid gap-3 sm:grid-cols-3"><Card className="flex items-center gap-3 p-4"><span className="grid h-9 w-9 place-items-center rounded-xl bg-brand-soft text-brand"><Bot size={17} /></span><div><p className="text-[10px] text-muted">已接入</p><p className="mt-0.5 text-sm font-semibold">{skills.filter((skill) => skill.available).length} / 5 Skills</p></div></Card><Card className="flex items-center gap-3 p-4"><span className="grid h-9 w-9 place-items-center rounded-xl bg-[#edf2ff] text-[#5075bb]"><Gauge size={17} /></span><div><p className="text-[10px] text-muted">平均任务成功率</p><p className="mt-0.5 text-sm font-semibold">{skills.length ? `${Math.round(skills.reduce((sum, skill) => sum + skill.task_success, 0) / skills.length * 100)}%` : "—"}</p></div></Card><Card className="flex items-center gap-3 p-4"><span className="grid h-9 w-9 place-items-center rounded-xl bg-amber-soft text-amber-text"><CircleDollarSign size={17} /></span><div><p className="text-[10px] text-muted">每次运行均值成本</p><p className="mt-0.5 text-sm font-semibold">${skills.length ? (skills.reduce((sum, skill) => sum + skill.token_cost, 0) / skills.length).toFixed(4) : "—"}</p></div></Card></div>
    <div className="grid gap-4 xl:grid-cols-2">{skills.map((skill) => <Card key={skill.name}><CardHeader title={skill.label} description={skill.name} action={<Badge tone={skill.available ? "green" : "gray"}>{skill.available ? "已接入" : "Mock / 待实现"}</Badge>} /><div className="grid grid-cols-2 gap-x-5 gap-y-4 px-5 pb-5 pt-5 md:px-6">{measures.map(({ key, label, Icon }) => <div key={key}><div className="mb-2 flex items-center justify-between gap-2 text-[10px]"><span className="flex items-center gap-1.5 text-muted"><Icon size={12} />{label}</span><strong>{Math.round(skill[key] * 100)}%</strong></div><Progress value={skill[key] * 100} color={skill[key] >= 0.9 ? "bg-brand" : "bg-[#d49a39]"} /></div>)}<div className="rounded-xl bg-canvas p-3"><p className="text-[10px] text-muted">P95 延迟</p><p className="mt-1 text-sm font-semibold">{skill.latency_ms.toLocaleString()} <span className="text-[10px] font-normal text-muted">ms</span></p></div><div className="rounded-xl bg-canvas p-3"><p className="text-[10px] text-muted">单次 Token 成本</p><p className="mt-1 text-sm font-semibold">${skill.token_cost.toFixed(4)}</p></div></div><div className="flex items-center justify-between border-t border-line px-5 py-3 text-[10px] text-muted md:px-6"><span>Prompt {skill.prompt_version}</span><button className="flex items-center gap-1 font-semibold text-brand">查看评测报告 <ArrowUpRight size={12} /></button></div></Card>)}</div>
    <p className="mt-4 text-[10px] text-muted">可用率读取 GET /api/dashboard/overview；当前后端尚无评测得分接口，六维分数使用统一 SkillSummary mock 类型展示。</p>
  </>;
}
