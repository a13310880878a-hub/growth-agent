"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

export default function InvitePage() {
  const router = useRouter();
  const [token, setToken] = useState("");
  const [form, setForm] = useState({ full_name: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => setToken(new URLSearchParams(window.location.search).get("token") || ""), []);
  async function accept(event) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const response = await fetch("/api/auth/invitations/accept", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...form, token }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "邀请接受失败");
      window.localStorage.setItem("growth_agent_token", data.access_token);
      window.localStorage.removeItem("growth_agent_api_key");
      router.replace("/settings");
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  return <div className="mx-auto max-w-lg space-y-5"><div><p className="text-[10px] font-semibold uppercase tracking-[.18em] text-brand">Workspace invitation</p><h1 className="mt-2 text-2xl font-semibold">加入工作区</h1><p className="mt-2 text-sm text-muted">创建登录密码后即可访问邀请你的客户工作区。</p></div><form onSubmit={accept} className="space-y-4 rounded-2xl border border-line bg-white p-5 shadow-card"><label className="block text-xs font-medium">姓名<input required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} className="mt-1.5 w-full rounded-xl border border-line px-3 py-2.5 text-sm" /></label><label className="block text-xs font-medium">设置密码（至少 12 位）<input type="password" required minLength={12} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} className="mt-1.5 w-full rounded-xl border border-line px-3 py-2.5 text-sm" /></label>{error && <p role="alert" className="text-sm text-red-600">{error}</p>}<button disabled={busy || !token} className="w-full rounded-xl bg-brand px-4 py-3 text-sm font-semibold text-white disabled:opacity-50">{busy ? "处理中…" : token ? "接受邀请" : "邀请链接无效"}</button></form></div>;
}
