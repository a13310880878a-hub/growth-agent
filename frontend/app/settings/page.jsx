"use client";

import { useEffect, useId, useState } from "react";
import { Eye, EyeOff, KeyRound, LogOut, Plus, RefreshCw, ShieldCheck, UserPlus, X } from "lucide-react";
import { Card, CardHeader } from "../../components/ui";

const API = "";
const tokenNow = () => typeof window === "undefined" ? "" : window.localStorage.getItem("growth_agent_token") || "";
async function call(path, init = {}) {
  const token = tokenNow();
  const response = await fetch(`${API}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}), ...(init.headers || {}) },
    cache: "no-store",
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || `请求失败 (${response.status})`);
  return data;
}

const fieldLabelClassName = "block text-xs font-medium text-ink";
const fieldInputClassName = "w-full rounded-xl border border-line bg-white py-2.5 pl-3 text-sm outline-none focus:border-brand";

function Field({ label, ...props }) {
  return <label className={fieldLabelClassName}>{label}<input {...props} className={`${fieldInputClassName} mt-1.5 pr-3`} /></label>;
}

function PasswordField({ label, ...props }) {
  const id = useId();
  const [visible, setVisible] = useState(false);
  const toggleLabel = visible ? "隐藏密码" : "显示密码";
  const ToggleIcon = visible ? EyeOff : Eye;

  return (
    <div>
      <label htmlFor={id} className={fieldLabelClassName}>{label}</label>
      <div className="relative mt-1.5">
        <input
          {...props}
          id={id}
          type={visible ? "text" : "password"}
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          className={`${fieldInputClassName} pr-12`}
        />
        <button
          type="button"
          aria-label={toggleLabel}
          title={toggleLabel}
          onClick={() => setVisible((current) => !current)}
          className="absolute inset-y-0 right-0 flex w-11 items-center justify-center rounded-r-xl text-muted hover:text-ink focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brand"
        >
          <ToggleIcon size={18} aria-hidden="true" />
        </button>
      </div>
    </div>
  );
}

export default function SettingsPage() {
  const [token, setToken] = useState("");
  const [hasSavedKey, setHasSavedKey] = useState(false);
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({ workspace_name: "", full_name: "", email: "", password: "" });
  const [account, setAccount] = useState(null);
  const [members, setMembers] = useState([]);
  const [keys, setKeys] = useState([]);
  const [subscription, setSubscription] = useState(null);
  const [plans, setPlans] = useState([]);
  const [invoices, setInvoices] = useState([]);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [invite, setInvite] = useState({ email: "", role: "member" });
  const [newKeyName, setNewKeyName] = useState("");
  const [newKeyValue, setNewKeyValue] = useState("");

  async function load() {
    const [me, memberData, keyData, subData, planData] = await Promise.all([
      call("/api/account/me"), call("/api/account/members"), call("/api/account/keys"),
      call("/api/account/subscription"), call("/api/account/plans"),
    ]);
    setAccount(me); setMembers(memberData.members); setKeys(keyData.keys);
    setSubscription(subData.subscription); setInvoices(subData.invoices); setPlans(planData.plans);
  }

  useEffect(() => {
    const existing = tokenNow();
    setToken(existing);
    setHasSavedKey(Boolean(window.localStorage.getItem("growth_agent_api_key")));
    if (existing) load().catch((e) => setError(e.message));
  }, []);

  async function authenticate(event) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const endpoint = mode === "login" ? "/api/auth/login" : mode === "claim" ? "/api/auth/claim" : "/api/auth/register";
      const payload = mode === "login" ? { email: form.email, password: form.password } : mode === "claim" ? { full_name: form.full_name, email: form.email, password: form.password } : form;
      const savedApiKey = window.localStorage.getItem("growth_agent_api_key") || "";
      const response = await fetch(`${API}${endpoint}`, { method: "POST", headers: { "Content-Type": "application/json", ...(mode === "claim" && savedApiKey ? { "X-API-Key": savedApiKey } : {}) }, body: JSON.stringify(payload) });
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "登录失败");
      window.localStorage.setItem("growth_agent_token", result.access_token);
      window.localStorage.removeItem("growth_agent_api_key");
      setToken(result.access_token); setNotice("已登录工作区"); await load(); window.location.reload();
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  async function runAction(action, success) {
    setBusy(true); setError(""); setNotice("");
    try { await action(); await load(); setNotice(success); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  async function createInvite(event) {
    event.preventDefault();
    await runAction(async () => {
      const data = await call("/api/account/invitations", { method: "POST", body: JSON.stringify(invite) });
      await navigator.clipboard.writeText(data.invite_url);
      setNotice(`邀请链接已复制，7 天内有效：${data.invite_url}`); setInvite({ email: "", role: "member" });
    }, "邀请链接已复制");
  }

  async function createKey(event) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      const data = await call("/api/account/keys", { method: "POST", body: JSON.stringify({ name: newKeyName }) });
      setNewKeyValue(data.api_key); setNewKeyName(""); await load();
      setNotice("新密钥已创建。请复制保存，离开本页后将无法再次查看。");
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }

  function logout() { window.localStorage.removeItem("growth_agent_token"); setToken(""); setAccount(null); window.location.reload(); }

  if (!token) return <div className="mx-auto max-w-xl space-y-5">
    <div><p className="text-[10px] font-semibold uppercase tracking-[.18em] text-brand">Workspace access</p><h1 className="mt-2 text-2xl font-semibold">账户与工作区</h1><p className="mt-2 text-sm text-muted">登录后管理成员、订阅和 API Key。</p></div>
    <Card><div className="flex border-b border-line">{["login", "register"].map((item) => <button key={item} onClick={() => setMode(item)} className={`flex-1 px-4 py-3 text-sm font-medium ${mode === item ? "text-brand" : "text-muted"}`}>{item === "login" ? "登录" : "创建账户"}</button>)}</div>
      <form onSubmit={authenticate} className="space-y-4 p-5">{mode !== "login" && <>{mode === "register" && <Field label="工作区名称" value={form.workspace_name} required minLength={2} onChange={(e) => setForm({ ...form, workspace_name: e.target.value })} placeholder="例如：醒图出海团队" />}<Field label="你的姓名" value={form.full_name} required onChange={(e) => setForm({ ...form, full_name: e.target.value })} placeholder="姓名" /></>}
        <Field label="邮箱" type="email" autoComplete="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="you@company.com" />
        <PasswordField key={mode} label="密码（至少 12 位）" autoComplete={mode === "login" ? "current-password" : "new-password"} required minLength={12} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} placeholder="至少 12 个字符" />
        {error && <p role="alert" className="text-sm text-red-600">{error}</p>}<button disabled={busy} className="w-full rounded-xl bg-brand px-4 py-3 text-sm font-semibold text-white disabled:opacity-50">{busy ? "处理中…" : mode === "login" ? "登录" : mode === "claim" ? "绑定现有工作区" : "创建 14 天试用工作区"}</button>
      </form></Card>
      {mode !== "claim" && hasSavedKey && <button onClick={() => setMode("claim")} className="w-full rounded-xl border border-line bg-white px-4 py-3 text-sm font-medium">用已保存的租户 API Key 绑定现有工作区</button>}
      <p className="text-xs leading-5 text-muted">当前为 MVP 账户系统。正式开放注册前还需配置邮箱验证和反滥用保护。</p>
    </div>;

  return <div className="space-y-6">
    <div className="flex flex-wrap items-end justify-between gap-3"><div><p className="text-[10px] font-semibold uppercase tracking-[.18em] text-brand">Workspace settings</p><h1 className="mt-2 text-2xl font-semibold">账户与订阅</h1><p className="mt-2 text-sm text-muted">管理 {account?.workspace?.name || "工作区"} 的成员权限、订阅和接入密钥。</p></div><div className="flex gap-2"><button onClick={() => load().catch((e) => setError(e.message))} className="flex items-center gap-2 rounded-xl border border-line bg-white px-3 py-2 text-xs"><RefreshCw size={14} />刷新</button><button onClick={logout} className="flex items-center gap-2 rounded-xl border border-line bg-white px-3 py-2 text-xs"><LogOut size={14} />退出</button></div></div>
    {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div>}{error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
    <div className="grid gap-5 xl:grid-cols-2">
      <Card><CardHeader title="工作区成员" description={`当前 ${members.length} 位成员 · 你的角色：${account?.role || "—"}`} /><div className="divide-y divide-line px-5">{members.map((member) => <div key={member.membership_id} className="flex flex-wrap items-center gap-2 py-3"><div className="min-w-0 flex-1"><p className="text-sm font-medium">{member.full_name}</p><p className="mt-0.5 text-xs text-muted">{member.email}</p></div>{member.role === "owner" ? <span className="rounded-full bg-canvas px-2.5 py-1 text-[10px] text-muted">所有者</span> : <><select aria-label={`${member.full_name} 角色`} disabled={account?.role !== "owner"} value={member.role} onChange={(e) => runAction(() => call(`/api/account/members/${member.membership_id}`, { method: "PATCH", body: JSON.stringify({ role: e.target.value }) }), "成员角色已更新")} className="rounded-lg border border-line bg-white px-2 py-1.5 text-[10px]"><option value="member">成员</option><option value="admin">管理员</option></select><button onClick={() => runAction(() => call(`/api/account/members/${member.membership_id}`, { method: "DELETE" }), "成员已移除")} className="rounded-lg border border-line px-2 py-1.5 text-[10px]">移除</button></>}</div>)}</div><form onSubmit={createInvite} className="flex flex-wrap items-end gap-2 border-t border-line p-5"><label className="min-w-48 flex-1 text-xs font-medium">邀请邮箱<input type="email" required value={invite.email} onChange={(e) => setInvite({ ...invite, email: e.target.value })} className="mt-1.5 w-full rounded-xl border border-line px-3 py-2.5 text-sm" /></label><select aria-label="成员角色" value={invite.role} onChange={(e) => setInvite({ ...invite, role: e.target.value })} className="rounded-xl border border-line bg-white px-3 py-2.5 text-xs"><option value="member">成员</option><option value="admin">管理员</option></select><button disabled={busy} className="flex items-center gap-1 rounded-xl bg-brand px-3 py-2.5 text-xs font-semibold text-white"><UserPlus size={14} />邀请</button></form></Card>
      <Card><CardHeader title="当前订阅" description="试用期结束后可选择付费套餐" /><div className="px-5 pb-5"><div className="flex items-center justify-between rounded-xl bg-canvas p-4"><div><p className="font-semibold">{plans.find((p) => p.code === subscription?.plan_code)?.name || "试用版"}</p><p className="mt-1 text-xs text-muted">状态：{subscription?.status || "未创建"}{subscription?.current_period_end ? ` · 到期 ${new Date(subscription.current_period_end).toLocaleDateString("zh-CN")}` : ""}</p></div><span className="text-sm font-semibold">{subscription?.amount_minor ? `¥${(subscription.amount_minor / 100).toLocaleString()}/月` : "免费"}</span></div>
          <div className="mt-4 grid gap-3 sm:grid-cols-2">{plans.filter((p) => p.code !== "trial").map((plan) => <div key={plan.code} className="rounded-xl border border-line p-4"><p className="text-sm font-semibold">{plan.name}</p><p className="mt-1 text-lg font-semibold">{plan.price_monthly_minor ? `¥${(plan.price_monthly_minor / 100).toLocaleString()}` : "询价"}<small className="ml-1 text-xs font-normal text-muted">{plan.price_monthly_minor ? "/月" : ""}</small></p><ul className="my-3 space-y-1 text-[11px] text-muted">{plan.features.map((feature) => <li key={feature}>• {feature}</li>)}</ul><button disabled={busy} onClick={() => runAction(async () => { const result = await call("/api/account/subscription/select", { method: "POST", body: JSON.stringify({ plan_code: plan.code }) }); setNotice(result.message); }, "套餐请求已提交")} className="w-full rounded-lg border border-line px-3 py-2 text-xs font-medium hover:border-brand">{plan.code === "enterprise" ? "联系团队" : "选择套餐"}</button></div>)}</div>
          <p className="mt-3 text-[11px] leading-5 text-muted">价格是早期建议价。当前没有接入微信支付、支付宝或 Stripe，选套餐只会生成待处理账单，不会扣款。</p>
          {invoices.length > 0 && <div className="mt-4 border-t border-line pt-3"><p className="mb-2 text-xs font-semibold">账单记录</p>{invoices.map((invoice) => <div key={invoice.id} className="flex justify-between py-1.5 text-xs text-muted"><span>{invoice.invoice_number} · {invoice.status}</span><span>¥{(invoice.amount_minor / 100).toLocaleString()}</span></div>)}</div>}
        </div></Card>
    </div>
    <Card><CardHeader title="API Key" description="给外部系统或自动化脚本调用 Growth Agent。每个密钥只在创建时显示一次。" /><div className="px-5 pb-5">{newKeyValue && <div className="mb-4 flex flex-wrap items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3"><code className="min-w-0 flex-1 break-all text-xs">{newKeyValue}</code><button onClick={() => navigator.clipboard.writeText(newKeyValue)} className="rounded-lg bg-white px-3 py-2 text-xs">复制</button><button onClick={() => setNewKeyValue("")} aria-label="隐藏密钥" className="p-2"><X size={14} /></button></div>}
      <form onSubmit={createKey} className="mb-4 flex flex-wrap gap-2"><input value={newKeyName} onChange={(e) => setNewKeyName(e.target.value)} required placeholder="密钥名称，例如：生产环境" className="min-w-52 flex-1 rounded-xl border border-line px-3 py-2.5 text-sm" /><button disabled={busy} className="flex items-center gap-1 rounded-xl bg-brand px-3 py-2.5 text-xs font-semibold text-white"><Plus size={14} />创建密钥</button></form>
      <div className="divide-y divide-line">{keys.map((key) => <div key={key.id} className="flex flex-wrap items-center gap-3 py-3"><KeyRound size={15} className="text-muted" /><div className="min-w-0 flex-1"><p className="text-sm font-medium">{key.name} {key.revoked && <span className="text-red-600">· 已撤销</span>}</p><p className="mt-0.5 font-mono text-[11px] text-muted">{key.prefix}•••••• · 创建于 {new Date(key.created_at).toLocaleDateString("zh-CN")}</p></div>{!key.revoked && <button onClick={() => runAction(() => call(`/api/account/keys/${key.id}`, { method: "DELETE" }), "API Key 已撤销")} className="rounded-lg border border-line px-3 py-2 text-xs">撤销</button>}</div>)}</div>
      <p className="mt-3 flex items-center gap-1 text-[11px] text-muted"><ShieldCheck size={13} />数据库只保存密钥摘要；撤销后立即失效。</p>
    </div></Card>
  </div>;
}
