"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { ArrowRight, Clock3, Search } from "lucide-react";
import { DataSource } from "../../components/data-source";
import { Badge, Card, EmptyState, PageTitle } from "../../components/ui";
import { getWorkflows } from "../../lib/api";

const status = { waiting_for_human: ["待人工审核", "amber"], running: ["运行中", "blue"], completed: ["已完成", "green"], failed: ["失败", "red"] };

export default function WorkflowsPage() {
  const [filter, setFilter] = useState("all");
  const [search, setSearch] = useState("");
  const query = useQuery({ queryKey: ["workflows"], queryFn: getWorkflows });
  const workflows = useMemo(() => (query.data?.data || []).filter((item) => (filter === "all" || item.status === filter) && `${item.run_id} ${item.graph_name} ${item.current_node}`.toLowerCase().includes(search.toLowerCase())), [query.data, filter, search]);
  return <>
    <PageTitle eyebrow="Automation" title="工作流" description="查看增长闭环运行情况，并从中断节点继续审核。" action={<div className="flex items-center gap-2"><DataSource source={query.data?.source || "mock"} reason={query.data?.fallback_reason} /><Link href="/brief" className="rounded-xl bg-brand px-3.5 py-2.5 text-xs font-semibold text-white">从 Brief 创建</Link></div>} />
    <div className="mb-4 flex flex-col justify-between gap-3 sm:flex-row sm:items-center"><p className="text-xs text-muted">共 {workflows.length} 个工作流</p><div className="flex gap-2"><label className="relative"><Search size={13} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="搜索工作流" className="w-full rounded-lg border border-line bg-white py-2 pl-8 pr-3 text-xs outline-none focus:border-brand sm:w-48" /></label><select value={filter} onChange={(event) => setFilter(event.target.value)} className="rounded-lg border border-line bg-white px-3 py-2 text-xs text-muted outline-none"><option value="all">全部状态</option><option value="waiting_for_human">待人工审核</option><option value="running">运行中</option><option value="completed">已完成</option><option value="failed">失败</option></select></div></div>
    <Card className="overflow-hidden"><div className="hidden grid-cols-[1.5fr_1fr_1fr_1fr_130px] border-b border-line bg-[#fafcfb] px-5 py-3 text-[10px] font-semibold uppercase tracking-wide text-muted md:grid"><span>工作流 / ID</span><span>当前节点</span><span>状态</span><span>运行时间</span><span /></div><div className="divide-y divide-line">{workflows.map((item) => { const [label, tone] = status[item.status] || status.running; return <Link key={item.run_id} href={`/workflows/${item.run_id}`} className="grid gap-3 px-5 py-4 transition hover:bg-[#fbfdfc] md:grid-cols-[1.5fr_1fr_1fr_1fr_130px] md:items-center"><div><p className="text-sm font-semibold">Material growth loop</p><p className="mt-1 font-mono text-[10px] text-muted">{item.run_id} · Tenant {item.tenant_id}</p></div><div><p className="text-xs">{item.current_node || "—"}</p><p className="mt-1 text-[10px] text-muted">{item.graph_name}</p></div><div><Badge tone={tone}>{label}</Badge></div><div className="flex items-center gap-1.5 text-xs text-muted"><Clock3 size={13} />{item.created_at ? new Date(item.created_at).toLocaleString("zh-CN", { dateStyle: "short", timeStyle: "short" }) : "时间未知"}</div><div className="flex items-center justify-between text-xs font-medium text-brand">{item.status === "waiting_for_human" ? "前往审核" : "查看详情"}<ArrowRight size={14} /></div></Link>; })}{workflows.length === 0 && <EmptyState title="当前租户还没有工作流" detail="新建一个工作流即可开始增长闭环。" />}</div></Card>
    <p className="mt-4 text-[10px] text-muted">从已确认的 Brief 创建工作流；详情、审核和恢复由后端 workflow API 提供。</p>
  </>;
}
