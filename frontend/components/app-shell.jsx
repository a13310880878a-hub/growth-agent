"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Activity, AlertTriangle, ArrowUpRight, Bot, Boxes, CircleHelp, Command, FilePlus2, KeyRound, LayoutDashboard, UsersRound, Workflow, Settings2 } from "lucide-react";
import { useState } from "react";
import { cn } from "../lib/utils";

const links = [
  { href: "/dashboard", label: "核心看板", icon: LayoutDashboard },
  { href: "/workflows", label: "工作流", icon: Workflow },
  { href: "/brief", label: "创建 Brief", icon: FilePlus2 },
  { href: "/skills", label: "Skills", icon: Boxes },
  { href: "/badcases", label: "Badcases", icon: AlertTriangle },
  { href: "/creators", label: "达人库", icon: UsersRound },
  { href: "/settings", label: "账户与订阅", icon: Settings2 },
];

export function AppShell({ children }) {
  const pathname = usePathname();
  const [keyEntry, setKeyEntry] = useState(false);
  const [apiKey, setApiKey] = useState("");
  const [hasKey, setHasKey] = useState(() => typeof window !== "undefined" && Boolean(window.localStorage.getItem("growth_agent_api_key") || window.localStorage.getItem("growth_agent_token")));
  const saveKey = (event) => {
    event.preventDefault();
    if (apiKey.trim()) { window.localStorage.setItem("growth_agent_api_key", apiKey.trim()); window.localStorage.removeItem("growth_agent_token"); }
    else window.localStorage.removeItem("growth_agent_api_key");
    setHasKey(Boolean(apiKey.trim() || window.localStorage.getItem("growth_agent_token")));
    setApiKey("");
    setKeyEntry(false);
    window.location.reload();
  };
  return (
    <div className="min-h-screen bg-canvas lg:flex">
      <aside className="hidden w-[248px] shrink-0 border-r border-line bg-white px-4 py-5 lg:flex lg:flex-col">
        <Link href="/dashboard" className="mb-9 flex items-center gap-3 px-2">
          <span className="grid h-10 w-10 place-items-center rounded-2xl bg-brand text-white"><Bot size={21} /></span>
          <span><strong className="block text-[15px] tracking-tight">Growth Agent</strong><small className="text-xs text-muted">创作者增长工作台</small></span>
        </Link>
        <p className="px-3 pb-2 text-[10px] font-semibold uppercase tracking-[.16em] text-[#9ba7a2]">Workspace</p>
        <nav className="space-y-1">
          {links.map(({ href, label, icon: Icon }) => {
            const active = pathname === href || (href !== "/dashboard" && pathname.startsWith(href));
            return <Link key={href} href={href} className={cn("flex items-center gap-3 rounded-xl px-3 py-2.5 text-[13px] font-medium transition", active ? "bg-brand-soft text-brand-dark" : "text-[#68756f] hover:bg-canvas hover:text-ink")}><Icon size={17} strokeWidth={1.8} />{label}{label === "工作流" && <span className="ml-auto rounded-full bg-white px-2 py-0.5 text-[10px] text-muted">03</span>}</Link>;
          })}
        </nav>
        <div className="mt-auto rounded-2xl border border-line bg-[#fafcfb] p-4">
          <div className="mb-2 flex items-center gap-2 text-xs font-semibold"><span className="h-2 w-2 rounded-full bg-brand" />系统运行正常</div>
          <p className="text-[11px] leading-5 text-muted">AI 工作流已连接。敏感操作仍需人工审核。</p>
          <Link href="/workflows" className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-brand">查看工作流 <ArrowUpRight size={13} /></Link>
        </div>
        <div className="mt-4 flex items-center gap-3 border-t border-line px-2 pt-4">
          <div className="grid h-9 w-9 place-items-center rounded-full bg-[#edf1ee] text-xs font-bold text-[#66736e]">MD</div>
          <div className="min-w-0 flex-1"><p className="truncate text-xs font-semibold">Madoka Demo</p><p className="text-[10px] text-muted">试点空间 · Trial</p></div>
          <CircleHelp size={16} className="text-muted" />
        </div>
      </aside>
      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-20 flex h-[62px] items-center justify-between border-b border-line bg-white/90 px-4 backdrop-blur md:px-8">
          <div className="flex items-center gap-2 text-xs text-muted"><Command size={14} /> <span className="hidden sm:inline">Growth workspace</span><span>/</span><span className="font-medium text-ink">{links.find((item) => pathname.startsWith(item.href))?.label || "审核"}</span></div>
          <div className="flex items-center gap-3"><div className="hidden items-center gap-2 rounded-full border border-line px-3 py-1.5 text-[11px] text-muted sm:flex"><Activity size={13} className="text-brand" />{hasKey ? "工作区已连接" : "未配置 API Key"}</div><button onClick={() => setKeyEntry((value) => !value)} className="flex items-center gap-1.5 rounded-lg border border-line px-2.5 py-1.5 text-[11px] text-muted"><KeyRound size={13} />API Key</button><div className="grid h-8 w-8 place-items-center rounded-full bg-brand-soft text-[11px] font-semibold text-brand-dark lg:hidden">MD</div></div>
        </header>
        {keyEntry && <form onSubmit={saveKey} className="flex flex-wrap items-center justify-end gap-2 border-b border-line bg-amber-50 px-4 py-3 md:px-8"><span className="text-xs text-amber-900">输入该租户的 API Key 才能读取真实数据。</span><input aria-label="租户 API Key" type="password" value={apiKey} onChange={(event) => setApiKey(event.target.value)} placeholder={hasKey ? "输入新 Key，留空可移除" : "粘贴租户 API Key"} className="w-64 rounded-lg border border-line bg-white px-3 py-2 text-xs" /><button className="rounded-lg bg-brand px-3 py-2 text-xs font-semibold text-white">保存并刷新</button></form>}
        <main className="mx-auto max-w-[1440px] px-4 py-7 md:px-8 md:py-9">{children}</main>
      </div>
      <nav className="fixed inset-x-0 bottom-0 z-30 flex justify-around border-t border-line bg-white px-1 py-2 lg:hidden">
        {links.map(({ href, label, icon: Icon }) => <Link key={href} href={href} className={cn("flex min-w-[56px] flex-col items-center gap-1 py-1 text-[9px]", pathname.startsWith(href) ? "text-brand" : "text-muted")}><Icon size={18} />{label}</Link>)}
      </nav>
    </div>
  );
}
