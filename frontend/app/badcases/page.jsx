"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search, SlidersHorizontal } from "lucide-react";
import { DataSource } from "../../components/data-source";
import { Badge, Card, PageTitle } from "../../components/ui";
import { getBadcases } from "../../lib/api";

const tone = { reproduced: "green", new: "amber", in_progress: "blue" };
const statusText = { reproduced: "已复现", new: "待复现", in_progress: "复现中" };

export default function BadcasesPage() {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const query = useQuery({ queryKey: ["badcases"], queryFn: () => getBadcases() });
  const cases = useMemo(() => (query.data?.data.badcases || []).filter((item) => (status === "all" || item.reproduction_status === status) && `${item.skill_name} ${item.error_type} ${item.id}`.toLowerCase().includes(search.toLowerCase())), [query.data, search, status]);
  return <>
    <PageTitle eyebrow="Quality loop" title="Badcases" description="汇总需要复现和修正的问题，持续回流到 Skill 评测与提示词迭代。" action={<DataSource source={query.data?.source || "mock"} reason={query.data?.fallback_reason} />} />
    <Card className="mb-4 p-4"><div className="flex flex-col gap-3 md:flex-row"><label className="relative flex-1"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="搜索 Skill、错误类型或 ID" className="w-full rounded-xl border border-line py-2.5 pl-9 pr-3 text-xs outline-none focus:border-brand" /></label><label className="flex items-center gap-2 rounded-xl border border-line px-3 text-xs text-muted"><SlidersHorizontal size={14} /><select value={status} onChange={(event) => setStatus(event.target.value)} className="bg-transparent py-2.5 outline-none"><option value="all">全部状态</option><option value="new">待复现</option><option value="in_progress">复现中</option><option value="reproduced">已复现</option></select></label></div></Card>
    <Card className="overflow-hidden"><div className="hidden grid-cols-[80px_1.2fr_1.2fr_1fr_1.2fr] border-b border-line bg-[#fafcfb] px-5 py-3 text-[10px] font-semibold text-muted md:grid"><span>ID</span><span>Skill / 错误类型</span><span>原始输入摘要</span><span>复现状态</span><span>记录时间</span></div><div className="divide-y divide-line">{cases.map((item) => <div key={item.id} className="grid gap-3 px-5 py-4 md:grid-cols-[80px_1.2fr_1.2fr_1fr_1.2fr] md:items-center"><span className="font-mono text-[10px] text-muted">#{item.id}</span><div><p className="text-xs font-semibold">{item.skill_name || "unknown"}</p><p className="mt-1 text-[10px] text-rose-text">{item.error_type}</p></div><p className="max-w-xs truncate text-xs text-muted">{JSON.stringify(item.raw_input)}</p><div><Badge tone={tone[item.reproduction_status] || "gray"}>{statusText[item.reproduction_status] || item.reproduction_status}</Badge></div><span className="text-[10px] text-muted">{item.created_at ? new Date(item.created_at).toLocaleString("zh-CN", { dateStyle: "medium", timeStyle: "short" }) : "—"}</span></div>)}{cases.length === 0 && <div className="p-12 text-center text-xs text-muted">没有符合条件的 Badcase</div>}</div></Card>
    <p className="mt-4 text-[10px] text-muted">数据读取 GET /api/dashboard/badcases；状态筛选在前端执行。</p>
  </>;
}
