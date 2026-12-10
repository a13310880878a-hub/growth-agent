"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Check, Pencil, Send, ShieldAlert, ThumbsDown, ThumbsUp } from "lucide-react";
import { DataSource } from "../../../../components/data-source";
import { Badge, Card, CardHeader, PageTitle } from "../../../../components/ui";
import { getWorkflow, resumeWorkflow } from "../../../../lib/api";

export default function ReviewPage() {
  const { id } = useParams();
  const queryClient = useQueryClient();
  const workflowQuery = useQuery({ queryKey: ["workflow", id], queryFn: () => getWorkflow(String(id)), enabled: Boolean(id) });
  const [conclusion, setConclusion] = useState("");
  const [comment, setComment] = useState("");
  const [edits, setEdits] = useState("");
  const [budgetValue, setBudgetValue] = useState("");
  const workflow = workflowQuery.data?.data;
  const variants = workflow?.state?.artifacts?.material_generate?.variants || [];
  const pendingNode = workflow?.pending_interrupt?.node || workflow?.state?.hitl_pending?.node;
  const activeReviewNode = pendingNode || workflow?.current_node || "unknown";
  const [completedNode, setCompletedNode] = useState("");
  const previousNode = useRef(activeReviewNode);
  const completed = completedNode === activeReviewNode;
  const budgetRecommendation = workflow?.state?.artifacts?.data_collect?.budget_recommendation;
  const budgetReview = pendingNode === "hitl_budget_adjust";
  useEffect(() => {
    if (previousNode.current !== activeReviewNode) {
      previousNode.current = activeReviewNode;
      setCompletedNode("");
      setConclusion("");
      setComment("");
      setEdits("");
      setBudgetValue("");
    }
  }, [activeReviewNode]);
  const mutation = useMutation({ mutationFn: ({ action, payload }) => resumeWorkflow(String(id), action, payload), onSuccess: async () => { setCompletedNode(activeReviewNode); await queryClient.invalidateQueries({ queryKey: ["workflow", id] }); } });

  const submit = () => {
    if (!conclusion) return;
    const payload = { reviewer: "Madoka Demo", conclusion, comment, edited_content: edits || undefined, approved_variant_ids: conclusion === "approve" ? variants.slice(0, 2).map((v, i) => v.creative_id || `creative-${i + 1}`) : [], rejected_variant_ids: conclusion === "approve" ? variants.slice(2).map((v, i) => v.creative_id || `creative-${i + 3}`) : [], ...(budgetReview ? { approved_budget: Number(budgetValue || budgetRecommendation?.recommended_budget) } : {}) };
    mutation.mutate({ action: conclusion, payload });
  };

  return <>
    <Link href={`/workflows/${id}`} className="mb-5 inline-flex items-center gap-2 text-xs font-medium text-muted hover:text-ink"><ArrowLeft size={14} />返回工作流详情</Link>
    <PageTitle eyebrow="Human review · HITL" title={budgetReview ? "预算调整审核" : "素材审核"} description={budgetReview ? "检查归因建议和预算变化，确认后恢复工作流。" : "核对 AI 输出，记录人工结论和修改意见后恢复工作流。"} action={<DataSource source={workflowQuery.data?.source || "mock"} reason={workflowQuery.data?.fallback_reason} />} />
    {pendingNode && <div className="mb-4 flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-soft px-4 py-3 text-xs text-amber-text"><ShieldAlert size={15} />工作流暂停在 <code>{pendingNode}</code>，等待人工处理。</div>}
    <div className="grid gap-4 xl:grid-cols-[1.3fr_.7fr]">
      <div className="space-y-4"><Card><CardHeader title="AI 输出" description={`${variants.length} 个素材变体 · ${workflow?.run_id || id}`} /><div className="grid gap-3 px-5 pb-5 pt-4 md:grid-cols-2 md:px-6">{variants.map((variant, index) => <article key={variant.creative_id || index} className="rounded-xl border border-line p-4"><div className="mb-3 flex items-center justify-between"><Badge tone="blue">素材 {String(index + 1).padStart(2, "0")}</Badge><span className="font-mono text-[10px] text-muted">{variant.creative_id || `cr-${index + 1}`}</span></div><p className="text-sm font-semibold">{variant.hook || variant.copy}</p><p className="mt-2 text-xs leading-5 text-muted">{variant.copy}</p><div className="mt-3 rounded-lg bg-canvas p-3"><p className="mb-1 text-[10px] font-semibold text-muted">脚本</p><p className="text-xs leading-5">{variant.script}</p></div>{variant.storyboard?.length > 0 && <div className="mt-3 space-y-1">{variant.storyboard.map((scene, sceneIndex) => <p key={sceneIndex} className="text-[10px] text-muted">{sceneIndex + 1}. {scene.scene || scene.visual} · {scene.duration || scene.duration_seconds}s</p>)}</div>}</article>)}</div></Card>
        {workflow?.state?.artifacts?.ab_test_plan && <Card><CardHeader title="A/B 排期预览" description="审核素材后将进入测试矩阵" /><div className="divide-y divide-line px-5 pb-2 pt-2">{workflow.state.artifacts.ab_test_plan.test_matrix?.map((group) => <div key={group.group_id} className="flex justify-between py-3 text-xs"><span>{group.group_id} · {group.creative_id}</span><strong>{group.budget} {group.currency}</strong></div>)}</div></Card>}
      </div>
      <div className="space-y-4">{budgetReview && <Card><CardHeader title="归因预算建议" description="人工确认前不会调整实际预算" /><div className="space-y-3 px-5 pb-5 pt-4"><div className="grid grid-cols-2 gap-3"><div className="rounded-xl bg-canvas p-3"><p className="text-[10px] text-muted">当前预算</p><p className="mt-1 text-sm font-semibold">{budgetRecommendation?.current_budget ?? "—"}</p></div><div className="rounded-xl bg-brand-soft p-3"><p className="text-[10px] text-brand-dark">建议预算</p><p className="mt-1 text-sm font-semibold text-brand-dark">{budgetRecommendation?.recommended_budget ?? "—"}</p></div></div><label className="block text-xs font-semibold">确认或修改金额<input type="number" min="0" value={budgetValue || budgetRecommendation?.recommended_budget || ""} onChange={(event) => setBudgetValue(event.target.value)} className="mt-2 w-full rounded-xl border border-line px-3 py-2.5 text-xs outline-none focus:border-brand" /></label><p className="text-[10px] leading-5 text-muted">{budgetRecommendation?.reason || "归因建议进入预算人工确认节点。"}</p></div></Card>}<Card><CardHeader title="人工结论" description={budgetReview ? "选择是否执行预算建议" : "请结合 brief 与品牌规范审核"} /><div className="space-y-4 px-5 pb-5 pt-4 md:px-6"><div className="grid grid-cols-3 gap-2">{[{ value: "approve", label: "采纳", icon: ThumbsUp, color: "green" }, { value: "reject", label: "驳回", icon: ThumbsDown, color: "red" }, { value: "edit", label: "修改后采纳", icon: Pencil, color: "blue" }].map(({ value, label, icon: Icon, color }) => <button type="button" key={value} onClick={() => setConclusion(value)} className={`flex flex-col items-center gap-2 rounded-xl border px-2 py-3 text-[10px] font-semibold transition ${conclusion === value ? "border-brand bg-brand-soft text-brand-dark" : "border-line text-muted hover:bg-canvas"}`}><Icon size={16} />{label}</button>)}</div><label className="block"><span className="mb-2 block text-xs font-semibold">修改意见</span><textarea value={comment} onChange={(event) => setComment(event.target.value)} rows={4} placeholder="例如：保留轻巧卖点，调整开场镜头，避免绝对化表达…" className="w-full resize-y rounded-xl border border-line bg-white px-3 py-2.5 text-xs leading-5 outline-none transition focus:border-brand" /></label>{conclusion === "edit" && <label className="block"><span className="mb-2 block text-xs font-semibold">修改后的内容</span><textarea value={edits} onChange={(event) => setEdits(event.target.value)} rows={3} placeholder="输入修改后文案或脚本" className="w-full resize-y rounded-xl border border-line bg-white px-3 py-2.5 text-xs leading-5 outline-none focus:border-brand" /></label>}<button type="button" onClick={submit} disabled={!conclusion || mutation.isPending || completed} className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand px-4 py-3 text-xs font-semibold text-white transition hover:bg-brand-dark disabled:cursor-not-allowed disabled:opacity-50">{completed ? <><Check size={15} />结论已记录</> : mutation.isPending ? "提交中…" : <><Send size={14} />提交结论并恢复工作流</>}</button>{mutation.error && <p className="rounded-lg bg-rose-soft p-3 text-[11px] leading-5 text-rose-text">{mutation.error.message}</p>}{completed && <div className="rounded-xl bg-brand-soft p-3 text-[11px] leading-5 text-brand-dark"><p className="font-semibold">人工结论：{({ approve: "采纳", reject: "驳回", edit: "修改后采纳" })[conclusion]}</p><p className="mt-1">修改意见：{comment || "未填写"}</p>{edits && <p className="mt-1">修改内容：{edits}</p>}<p className="mt-1 text-brand-dark/80">{workflowQuery.data?.source === "mock" ? "Mock 模式已本地记录；后端未保存此演示状态。" : "审核请求已提交，工作流已请求恢复。"}</p></div>}</div></Card>
        {workflow?.state?.artifacts?.settlement && <Card><CardHeader title="结算单预览" description="工作流已有结算产出" /><div className="space-y-2 px-5 pb-5 pt-3 text-xs"><p>金额：<strong>{workflow.state.artifacts.settlement.amount} {workflow.state.artifacts.settlement.currency}</strong></p><p>状态：{workflow.state.artifacts.settlement.status}</p><p>异常：{workflow.state.artifacts.settlement.exceptions?.length || 0} 项</p></div></Card>}
        <Card><CardHeader title="审核说明" /><div className="px-5 pb-5 pt-3 text-[11px] leading-5 text-muted md:px-6"><p>• 确认素材符合目标市场、语种和平台规范。</p><p>• 对采纳、驳回或修改的判断写明原因，便于后续复盘。</p><p>• 编辑内容仅作为审核 payload 提交，由工作流节点接收。</p></div></Card></div>
    </div>
  </>;
}
