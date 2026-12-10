"use client";

import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search, UsersRound } from "lucide-react";
import { DataSource } from "../../components/data-source";
import { Badge, Card, PageTitle } from "../../components/ui";
import { getCreators } from "../../lib/api";

const statusTone = { 已合作: "green", 待审核: "amber", 可合作: "blue", 待完善: "gray" };

export default function CreatorsPage() {
  const [search, setSearch] = useState("");
  const [tier, setTier] = useState("all");
  const query = useQuery({ queryKey: ["creators", tier], queryFn: () => getCreators(1, tier) });
  const creators = useMemo(() => (query.data?.data || []).filter((creator) => (tier === "all" || creator.tier === tier) && `${creator.handle} ${creator.platform} ${creator.market} ${creator.language}`.toLowerCase().includes(search.toLowerCase())), [query.data, search, tier]);
  const scoredCreators = creators.filter((creator) => creator.score != null);
  const averageScore = scoredCreators.length ? scoredCreators.reduce((sum, creator) => sum + creator.score, 0) / scoredCreators.length : null;
  return <>
    <PageTitle eyebrow="Creator ecosystem" title="达人库" description="按平台、市场、语种和历史合作评分筛选合适的创作者。" action={<DataSource source={query.data?.source || "mock"} reason={query.data?.fallback_reason} />} />
    <div className="mb-4 grid gap-3 sm:grid-cols-3"><Card className="flex items-center gap-3 p-4"><span className="grid h-9 w-9 place-items-center rounded-xl bg-brand-soft text-brand"><UsersRound size={16} /></span><div><p className="text-[10px] text-muted">达人总数</p><p className="text-sm font-semibold">{creators.length}</p></div></Card><Card className="p-4"><p className="text-[10px] text-muted">平均历史评分</p><p className="mt-1 text-sm font-semibold">{averageScore != null ? averageScore.toFixed(1) : "—"} <span className="text-[10px] font-normal text-muted">/ 100</span></p></Card><Card className="p-4"><p className="text-[10px] text-muted">待完善档案</p><p className="mt-1 text-sm font-semibold">{creators.filter((creator) => creator.status === "待完善").length} <span className="text-[10px] font-normal text-muted">位</span></p></Card></div>
    <Card className="mb-4 p-4"><div className="flex flex-col gap-3 sm:flex-row"><label className="relative flex-1"><Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="搜索达人、平台、市场或语种" className="w-full rounded-xl border border-line py-2.5 pl-9 pr-3 text-xs outline-none focus:border-brand" /></label><select value={tier} onChange={(event) => setTier(event.target.value)} className="rounded-xl border border-line bg-white px-3 py-2.5 text-xs text-muted outline-none"><option value="all">全部分层</option><option>T1</option><option>T2</option><option>T3</option></select></div></Card>
    <Card className="overflow-hidden"><div className="hidden grid-cols-[1.5fr_1fr_1fr_1fr_1fr_120px] border-b border-line bg-[#fafcfb] px-5 py-3 text-[10px] font-semibold text-muted md:grid"><span>创作者</span><span>平台</span><span>受众</span><span>历史评分</span><span>互动率</span><span>状态</span></div><div className="divide-y divide-line">{creators.map((creator) => <div key={creator.id} className="grid gap-3 px-5 py-4 md:grid-cols-[1.5fr_1fr_1fr_1fr_1fr_120px] md:items-center"><div className="flex items-center gap-3"><span className="grid h-9 w-9 place-items-center rounded-full bg-[#eef3f0] text-[10px] font-bold text-[#66756e]">{creator.handle.replace("@", "").slice(0, 2).toUpperCase()}</span><div><p className="text-xs font-semibold">{creator.handle}</p><p className="mt-1 text-[10px] text-muted">{creator.followers.toLocaleString()} 粉丝 · {creator.tier}</p></div></div><span className="text-xs">{creator.platform}</span><span className="text-xs">{creator.market || "市场待补充"} · {creator.language}</span><div className="flex items-center gap-2"><strong className="text-xs">{creator.score ?? "—"}</strong>{creator.score != null && <div className="h-1.5 w-14 overflow-hidden rounded-full bg-[#edf1ee]"><div className="h-full rounded-full bg-brand" style={{ width: `${creator.score}%` }} /></div>}</div><span className="text-xs">{creator.engagement != null ? `${creator.engagement}%` : "—"}</span><Badge tone={statusTone[creator.status] || "gray"}>{creator.status}</Badge></div>)}{creators.length === 0 && <div className="p-12 text-center text-xs text-muted">没有符合条件的达人</div>}</div></Card>
    <p className="mt-4 text-[10px] text-muted">列表通过 GET /api/dashboard/creators 读取；市场、互动率和合作状态目前不在 Creator 模型字段中，所以缺失值会留空。</p>
  </>;
}
