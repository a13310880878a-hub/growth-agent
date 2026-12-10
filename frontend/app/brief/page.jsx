"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { ArrowLeft, Bot, CircleHelp, FileText, Sparkles, Upload } from "lucide-react";
import { Badge, Card, CardHeader, PageTitle } from "../../components/ui";
import { assistBrief, importBrief, startWorkflow } from "../../lib/api";

const initialBrief = {
  product_name: "",
  campaign_goal: "",
  market: "",
  language: "",
  platforms: [],
  target_audience: "",
  creator_collaboration_budget: "",
  ad_spend_budget: "",
  timeline: "",
  confirmed_selling_points: "",
  restrictions: "",
};

const fieldClass = "mt-1.5 w-full rounded-xl border border-line bg-white px-3 py-2.5 text-sm outline-none transition focus:border-brand";
const labelClass = "block text-xs font-medium text-ink";

export default function BriefPage() {
  const router = useRouter();
  const [brief, setBrief] = useState(initialBrief);
  const [sourceText, setSourceText] = useState("");
  const [sourceFile, setSourceFile] = useState(null);
  const [suggestions, setSuggestions] = useState({ creator_profile: [], content_directions: [], deliverables: [], success_metrics: [], compliance_checklist: [], questions_for_customer: [] });
  const [confirmed, setConfirmed] = useState(false);
  const importMutation = useMutation({
    mutationFn: () => importBrief({ text: sourceText, file: sourceFile }),
    onSuccess: (result) => {
      setBrief({
        product_name: result.product_name || "",
        campaign_goal: result.campaign_goal || "",
        market: result.market || "",
        language: result.language || "",
        platforms: result.platforms || [],
        target_audience: result.target_audience || "",
        creator_collaboration_budget: result.creator_collaboration_budget || "",
        ad_spend_budget: result.ad_spend_budget || "",
        timeline: result.timeline || "",
        confirmed_selling_points: (result.confirmed_selling_points || []).join("\n"),
        restrictions: (result.restrictions || []).join("\n"),
      });
      setSuggestions({
        creator_profile: result.creator_profile || [],
        content_directions: result.content_directions || [],
        deliverables: result.deliverables || [],
        success_metrics: result.success_metrics || [],
        compliance_checklist: result.compliance_checklist || [],
        questions_for_customer: result.questions_for_customer || [],
      });
      setConfirmed(false);
    },
  });
  const assist = useMutation({
    mutationFn: () => assistBrief({
      ...brief,
      confirmed_selling_points: brief.confirmed_selling_points.split("\n").map((item) => item.trim()).filter(Boolean),
      restrictions: brief.restrictions.split("\n").map((item) => item.trim()).filter(Boolean),
    }),
    onSuccess: (result) => setSuggestions(result),
  });
  const create = useMutation({
    mutationFn: async () => {
      const taskContext = {
        brief: {
          ...brief,
          confirmed_selling_points: brief.confirmed_selling_points.split("\n").map((item) => item.trim()).filter(Boolean),
          restrictions: brief.restrictions.split("\n").map((item) => item.trim()).filter(Boolean),
          ai_suggestions: suggestions,
          human_confirmed: true,
        },
      };
      const result = await startWorkflow(undefined, taskContext);
      if (result.source !== "api") throw new Error(result.fallback_reason || "请先配置有效的租户 API Key，再创建工作流。");
      return result.data;
    },
    onSuccess: (workflow) => router.push(`/workflows/${workflow.run_id}`),
  });
  const set = (key, value) => setBrief((current) => ({ ...current, [key]: value }));
  const requiredReady = brief.product_name && brief.campaign_goal && brief.market && brief.language && brief.platforms.length > 0 && brief.target_audience && brief.creator_collaboration_budget && brief.ad_spend_budget && brief.timeline && brief.confirmed_selling_points.trim();
  const listField = (key, title) => <label className={labelClass}>{title}<textarea className={fieldClass} rows={3} value={(suggestions?.[key] || []).join("\n")} onChange={(event) => setSuggestions((current) => ({ ...current, [key]: event.target.value.split("\n").filter(Boolean) }))} /></label>;

  return <>
    <Link href="/workflows" className="mb-5 inline-flex items-center gap-2 text-xs font-medium text-muted hover:text-ink"><ArrowLeft size={14} />返回工作流</Link>
    <PageTitle eyebrow="Campaign setup" title="推广 Brief" description="先填写你确定的产品与投放信息，AI 帮你整理达人画像和执行建议；确认后再创建工作流。" action={<Badge tone="blue">人来确认，AI 来补全</Badge>} />
    <div className="grid items-start gap-4 xl:grid-cols-[1.1fr_.9fr]">
      <div className="space-y-4">
      <Card>
        <CardHeader title="导入已有 Brief" description="上传文档或粘贴正文，AI 会提取字段供你核对。" />
        <div className="space-y-3 px-5 pb-5 pt-4">
          <label className={labelClass}>上传 DOCX / PDF / TXT / MD 文件<input type="file" accept=".docx,.pdf,.txt,.md" onChange={(event) => setSourceFile(event.target.files?.[0] || null)} className="mt-2 block w-full rounded-xl border border-line bg-white p-2 text-xs file:mr-3 file:rounded-lg file:border-0 file:bg-brand-soft file:px-3 file:py-2 file:text-xs file:font-semibold file:text-brand-dark" />{sourceFile && <span className="mt-1 block text-[10px] text-muted">已选：{sourceFile.name}</span>}</label>
          <div className="flex items-center gap-2 text-[10px] text-muted"><span className="h-px flex-1 bg-line" />或者粘贴正文<span className="h-px flex-1 bg-line" /></div>
          <label className={labelClass}>Brief 正文<textarea value={sourceText} onChange={(event) => setSourceText(event.target.value)} rows={4} className={fieldClass} placeholder="把飞书、企业微信或其他文档中的 Brief 正文粘贴到这里" /></label>
          <div className="flex items-start gap-2 rounded-lg bg-[#f5f8f6] p-3 text-[10px] leading-5 text-muted"><FileText size={13} className="mt-0.5 shrink-0 text-brand" /><span>文档文字会发送给项目配置的 OpenAI 模型进行提取；原始文件和正文不会保存到工作流。扫描版 PDF 暂不支持 OCR。</span></div>
          <button type="button" disabled={importMutation.isPending || (!sourceFile && !sourceText.trim())} onClick={() => importMutation.mutate()} className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand px-4 py-3 text-xs font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50"><Upload size={14} />{importMutation.isPending ? "正在读取并整理…" : "读取 Brief 并填入表单"}</button>
          {importMutation.error && <p className="rounded-lg bg-rose-soft p-3 text-xs leading-5 text-rose-text">{importMutation.error.message}</p>}
        </div>
      </Card>
      <Card>
        <CardHeader title="你已知的信息" description="带 * 的信息需要你提供。AI 不会替你编造产品卖点、预算或效果数据。" />
        <div className="grid gap-4 px-5 pb-6 pt-5 md:grid-cols-2">
          <label className={labelClass}>产品名称 *<input className={fieldClass} value={brief.product_name} onChange={(e) => set("product_name", e.target.value)} placeholder="例如：醒图相机" /></label>
          <label className={labelClass}>推广目标 *<input className={fieldClass} value={brief.campaign_goal} onChange={(e) => set("campaign_goal", e.target.value)} placeholder="例如：提升日本市场 App 下载" /></label>
          <label className={labelClass}>目标市场 *<input className={fieldClass} value={brief.market} onChange={(e) => set("market", e.target.value)} placeholder="例如：日本" /></label>
          <label className={labelClass}>内容语种 *<input className={fieldClass} value={brief.language} onChange={(e) => set("language", e.target.value)} placeholder="例如：日语" /></label>
          <fieldset className="md:col-span-2"><legend className={labelClass}>投放平台 *（可多选）</legend><div className="mt-2 flex flex-wrap gap-2">{[{ id: "tiktok", name: "TikTok" }, { id: "google", name: "Google" }, { id: "meta", name: "Meta / Instagram" }].map((platform) => <label key={platform.id} className={`flex cursor-pointer items-center gap-2 rounded-xl border px-3 py-2.5 text-xs transition ${brief.platforms.includes(platform.id) ? "border-brand bg-brand-soft text-brand-dark" : "border-line text-muted"}`}><input type="checkbox" checked={brief.platforms.includes(platform.id)} onChange={(event) => set("platforms", event.target.checked ? [...brief.platforms, platform.id] : brief.platforms.filter((item) => item !== platform.id))} className="accent-[#2f8067]" />{platform.name}</label>)}</div></fieldset>
          <label className={labelClass}>达人合作预算 *<input className={fieldClass} value={brief.creator_collaboration_budget} onChange={(e) => set("creator_collaboration_budget", e.target.value)} placeholder="例如：USD 3,000" /></label>
          <label className={labelClass}>广告投放预算 *<input className={fieldClass} value={brief.ad_spend_budget} onChange={(e) => set("ad_spend_budget", e.target.value)} placeholder="例如：USD 5,000" /></label>
          <label className={`${labelClass} md:col-span-2`}>目标受众 *<textarea className={fieldClass} rows={2} value={brief.target_audience} onChange={(e) => set("target_audience", e.target.value)} placeholder="例如：18–30 岁、喜欢手机摄影和短视频创作的用户" /></label>
          <label className={labelClass}>合作时间 *<input className={fieldClass} value={brief.timeline} onChange={(e) => set("timeline", e.target.value)} placeholder="例如：2026 年 7 月，持续 4 周" /></label>
          <label className={labelClass}>已确认的产品卖点 *<textarea className={fieldClass} rows={3} value={brief.confirmed_selling_points} onChange={(e) => set("confirmed_selling_points", e.target.value)} placeholder="一行一个，只写已确认的事实" /></label>
          <label className={`${labelClass} md:col-span-2`}>品牌限制或禁用说法<textarea className={fieldClass} rows={2} value={brief.restrictions} onChange={(e) => set("restrictions", e.target.value)} placeholder="例如：不声称照片效果适用于所有设备；不使用‘最好’等绝对化词语" /></label>
        </div>
      </Card>
      </div>

      <div className="space-y-4">
        <Card>
          <CardHeader title="AI 辅助完善" description="AI 根据你提供的事实提出草案，不会自动联系达人或启动真实投放。" />
          <div className="px-5 pb-5 pt-4">
            <div className="mb-4 flex items-start gap-3 rounded-xl bg-[#f5f8f6] p-3 text-xs leading-5 text-muted"><Bot size={16} className="mt-0.5 shrink-0 text-brand" /><p>请先填写左侧必填项。AI 会建议达人画像、内容方向、交付要求、效果指标和合规检查项。</p></div>
            <button type="button" disabled={!requiredReady || assist.isPending} onClick={() => assist.mutate()} className="flex w-full items-center justify-center gap-2 rounded-xl border border-brand px-4 py-3 text-xs font-semibold text-brand disabled:cursor-not-allowed disabled:opacity-50"><Sparkles size={15} />{assist.isPending ? "AI 正在整理 Brief…" : Object.values(suggestions).some((items) => items.length) ? "重新生成建议" : "AI 帮我完善 Brief"}</button>
            {assist.error && <p className="mt-3 rounded-lg bg-rose-soft p-3 text-xs leading-5 text-rose-text">{assist.error.message}</p>}
            <p className="mt-3 text-[10px] leading-5 text-muted">AI 辅助需要有效 API Key 和 OPENAI_API_KEY；下方建议栏也可手动填写。</p>
          </div>
        </Card>

        <Card>
          <CardHeader title="AI 建议（可编辑）" description="逐项检查后再确认；建议内容会随 Brief 保存。" />
          <div className="space-y-4 px-5 pb-5 pt-4">
            {listField("creator_profile", "建议达人画像（每行一项）")}
            {listField("content_directions", "内容方向（每行一项）")}
            {listField("deliverables", "建议交付（每行一项）")}
            {listField("success_metrics", "建议衡量指标（每行一项）")}
            {listField("compliance_checklist", "合规检查项（每行一项）")}
            {listField("questions_for_customer", "还需你确认的问题（每行一项）")}
          </div>
        </Card>

        <Card className="border-brand/20">
          <div className="p-5">
            <label className="flex items-start gap-3 text-xs leading-5 text-muted"><input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} className="mt-1 accent-[#2f8067]" /><span>我已核对产品卖点、预算和 AI 建议；这些信息可以作为本次工作流的 Brief。</span></label>
            <button type="button" disabled={!requiredReady || !confirmed || create.isPending} onClick={() => create.mutate()} className="mt-4 w-full rounded-xl bg-brand px-4 py-3 text-xs font-semibold text-white disabled:cursor-not-allowed disabled:opacity-50">{create.isPending ? "正在创建…" : "确认 Brief 并创建工作流"}</button>
            {create.error && <p className="mt-3 rounded-lg bg-rose-soft p-3 text-xs leading-5 text-rose-text">{create.error.message}</p>}
            <p className="mt-3 flex items-start gap-1.5 text-[10px] leading-5 text-muted"><CircleHelp size={12} className="mt-0.5 shrink-0" />当前工作流会保存 Brief；真实达人搜索、联系和投放仍需后续接入对应服务。</p>
          </div>
        </Card>
      </div>
    </div>
  </>;
}
