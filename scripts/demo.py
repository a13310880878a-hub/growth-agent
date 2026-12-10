#!/usr/bin/env python3
"""Run the Growth Agent closed-loop demo without external services.

The material generator, A/B planner, attribution rules, LangGraph workflow,
HITL interruptions, report template, and evaluation rubric are the project
implementations. The LLM response, metrics, creator review, settlement, and
human decisions are deterministic demo fixtures.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
import uuid
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from statistics import mean
from types import SimpleNamespace
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

try:
    from langgraph.checkpoint.memory import MemorySaver
    from langgraph.types import Command

    from app.eval.rubrics import scorecard
    from app.orchestrator.graph import create_material_growth_graph
    from app.orchestrator.state import initial_state
    from app.reports.weekly import TEMPLATE_PATH
    from app.skills.ab_test_planner import ABTestPlannerInput, ABTestPlannerSkill
    from app.skills.attribution import (
        AttributionInput,
        AttributionSkill,
        CampaignSpend,
        MetricInput,
    )
    from app.skills.attribution.skill import RULES_PATH
    from app.skills.material_generate import (
        MaterialGenerateInput,
        MaterialGenerateOutput,
        MaterialGenerateSkill,
    )
except ImportError as exc:
    raise SystemExit(
        "演示依赖尚未安装。请在仓库根目录先运行 `python3 -m pip install -e backend`，"
        "然后再运行 `python3 scripts/demo.py`。\n"
        f"缺少依赖：{exc}"
    ) from exc

LOGGER = logging.getLogger("growth_agent_demo")
TENANT_ID = 1
CAMPAIGN_ID = 7001


class DemoError(RuntimeError):
    """An actionable failure while preparing or running the demo."""


class FakeCompletions:
    """Small OpenAI-compatible structured-output client for local demos."""

    def __init__(self, language: str) -> None:
        normalized = language.strip().casefold()
        if normalized in {"japanese", "ja", "日本語"}:
            self.samples = [
                ("商品を手に取り、軽さと持ち運びやすさを紹介します。", "毎日の外出に、軽やかな使い心地を。", "商品をバッグに入れて出かける場面", "軽くて持ち運びやすいデザイン。"),
                ("出かける準備をしながら、商品の軽さを確かめます。", "持ち歩きやすさを、次のお出かけにも。", "出発前に商品を手に取る", "軽量設計で、持ち運びも簡単です。"),
                ("商品を使う一日の流れを短いカットでつなぎます。", "軽く、気軽に。あなたの毎日に。", "玄関で商品を持って出かける", "軽くて持ち運びやすいから、毎日使えます。"),
            ]
        elif normalized in {"chinese", "zh", "中文", "简体中文"}:
            self.samples = [
                ("拿起产品，展示它轻巧便携的特点，再呈现日常出行场景。", "轻巧好携带，让日常出行更轻松。", "把产品放入包中准备出门", "轻巧设计，随身携带更方便。"),
                ("从出门准备开始，用镜头展示产品便于携带的特点。", "轻松带上它，开启下一段行程。", "出发前拿起产品", "轻便易携，出行使用更自在。"),
                ("用几个简短镜头记录产品融入日常出行的过程。", "轻一点，出行更自在。", "在门口拿起产品准备出发", "轻巧便携，适合日常使用。"),
            ]
        else:
            self.samples = [
                ("Pick up the product and show its lightweight, portable design in an everyday outing.", "Light to carry, easy to take along every day.", "Packing the product into a bag before leaving", "A lightweight design that is easy to carry."),
                ("Start with getting ready to go out and show how easy the product is to carry.", "Take portability along on your next outing.", "Picking up the product before departure", "Lightweight and simple to bring along."),
                ("Connect short scenes showing the product as part of an everyday trip.", "A lighter way to go about your day.", "Taking the product from the entryway", "Portable design for everyday use."),
            ]

    async def parse(self, **_kwargs: Any) -> Any:
        variants = [
            {
                "script": script,
                "copy": copy_text,
                "storyboard": [
                    {"visual": visual, "voiceover": voiceover, "duration_seconds": 5},
                    {"visual": visual, "voiceover": voiceover, "duration_seconds": 5},
                ],
            }
            for script, copy_text, visual, voiceover in self.samples
        ]
        output = MaterialGenerateOutput.model_validate({"variants": variants})
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(parsed=output, content=None))],
            usage=SimpleNamespace(total_tokens=0),
        )


def _log(step: int, title: str, message: str) -> None:
    LOGGER.info("[%d/8] %s — %s", step, title, message)


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run an offline end-to-end Growth Agent closed-loop demo."
    )
    parser.add_argument(
        "--selling-point",
        default="軽くて持ち運びやすい",
        help="One product selling point (default: Japanese sample).",
    )
    parser.add_argument("--market", default="Japan", help="Target market.")
    parser.add_argument("--language", default="Japanese", help="Creative language.")
    parser.add_argument(
        "--platform", choices=("tiktok", "google", "meta"), default="tiktok"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "demo_runs",
        help="Directory for the readable Markdown and full JSON run artifacts.",
    )
    return parser.parse_args()


def _metrics_for_demo(*, tenant_id: int, as_of: date) -> list[MetricInput]:
    """Four days of deterministic metrics with decay and CPI guardrail signals."""

    roi_by_day = (Decimal("2.40"), Decimal("2.10"), Decimal("1.75"), Decimal("1.40"))
    rows: list[MetricInput] = []
    for creative_id in (101, 102):
        for index, roi in enumerate(roi_by_day):
            rows.append(
                MetricInput(
                    tenant_id=tenant_id,
                    campaign_id=CAMPAIGN_ID,
                    creative_id=creative_id,
                    platform="TK",
                    date=as_of - timedelta(days=len(roi_by_day) - 1 - index),
                    cpi=Decimal("4.20"),
                    cvr=Decimal("0.041"),
                    roi=roi,
                    retention_d1=Decimal("0.27"),
                    spend=Decimal("81.25"),
                )
            )
    return rows


def _weekly_report(metrics: list[MetricInput], *, tenant_name: str) -> tuple[str, dict[str, float]]:
    values = {
        "snapshot_count": len(metrics),
        "avg_cpi": mean(float(row.cpi) for row in metrics if row.cpi is not None),
        "avg_cvr": mean(float(row.cvr) for row in metrics if row.cvr is not None),
        "avg_roi": mean(float(row.roi) for row in metrics if row.roi is not None),
        "avg_retention_d1": mean(
            float(row.retention_d1) for row in metrics if row.retention_d1 is not None
        ),
    }
    end = max(row.date for row in metrics)
    start = end - timedelta(days=6)
    markdown = TEMPLATE_PATH.read_text(encoding="utf-8").format(
        tenant=tenant_name,
        period_start=start.isoformat(),
        period_end=end.isoformat(),
        snapshot_count=values["snapshot_count"],
        avg_cpi=f"{values['avg_cpi']:.2f}",
        avg_cvr=f"{values['avg_cvr']:.2%}",
        avg_roi=f"{values['avg_roi']:.2f}",
        avg_retention=f"{values['avg_retention_d1']:.2%}",
    )
    return markdown, values


async def run_demo(args: argparse.Namespace) -> None:
    if not args.selling_point.strip() or not args.market.strip() or not args.language.strip():
        raise DemoError("卖点、目标市场和语种都不能为空。")

    tenant_name = "Growth Agent 试点演示"
    demo_date = date.today()
    metric_rows = _metrics_for_demo(tenant_id=TENANT_ID, as_of=demo_date)
    material_skill = MaterialGenerateSkill(
        client=SimpleNamespace(
            beta=SimpleNamespace(
                chat=SimpleNamespace(completions=FakeCompletions(args.language))
            )
        ),
        memory_writer=lambda **_kwargs: None,
        badcase_writer=lambda **_kwargs: None,
    )
    material_input = MaterialGenerateInput(
        tenant_id=TENANT_ID,
        selling_points=[args.selling_point.strip()],
        market=args.market.strip(),
        language=args.language.strip(),
        platform=args.platform,
        brand_info={
            "name": "Growth Demo",
            "voice": "自然、清晰、避免夸大承诺",
            "guidelines": ["不编造性能数据", "使用目标语种"],
        },
        variant_count=3,
    )
    creative_output = await material_skill.run(material_input)
    if len(creative_output.variants) != 3:
        raise DemoError(f"素材生成返回 {len(creative_output.variants)} 个变体，预期为 3 个。")
    variants = creative_output.model_dump(mode="json", by_alias=True)
    _log(
        1,
        "输入素材 brief",
        f"卖点={args.selling_point}；市场={args.market}；语种={args.language}；平台={args.platform}",
    )
    _log(2, "素材批量生成", f"MaterialGenerateSkill 通过结构校验，生成 {len(creative_output.variants)} 个变体")
    for index, variant in enumerate(creative_output.variants, start=1):
        LOGGER.info("    变体 %d：%s", index, variant.copy_text)

    ab_skill = ABTestPlannerSkill(badcase_writer=lambda **_kwargs: None)
    attribution_skill = AttributionSkill(
        rules_path=RULES_PATH,
        badcase_writer=lambda **_kwargs: None,
    )

    async def material_runner(_context: dict[str, Any]) -> dict[str, Any]:
        return {"data": variants, "token_usage": {"total_tokens": creative_output.token_usage}}

    async def plan_runner(context: dict[str, Any]) -> dict[str, Any]:
        approved_ids = ["creative-1", "creative-2"]
        plan_input = ABTestPlannerInput(
            tenant_id=TENANT_ID,
            total_budget=Decimal("1000.00"),
            currency="USD",
            audience=[
                {
                    "segment_id": "target-segment",
                    "market": args.market,
                    "language": args.language,
                    "estimated_size": 25000,
                }
            ],
            thresholds={
                "max_cpi": "3.50",
                "min_cvr": "0.025",
                "min_roi": "1.20",
                "min_sample_size": 500,
            },
            creatives=[
                {
                    "creative_id": creative_id,
                    "market": args.market,
                    "language": args.language,
                }
                for creative_id in approved_ids
            ],
            start_date=demo_date,
            duration_days=7,
        )
        output = await ab_skill.run(plan_input)
        return {"data": output.model_dump(mode="json"), "token_usage": {"total_tokens": 0}}

    async def attribution_runner(_context: dict[str, Any]) -> dict[str, Any]:
        attribution_input = AttributionInput(
            tenant_id=TENANT_ID,
            metrics=metric_rows,
            campaigns=[
                CampaignSpend(
                    campaign_id=CAMPAIGN_ID,
                    platform="TK",
                    budget=Decimal("1000.00"),
                    spend=Decimal("650.00"),
                    target_cpi=Decimal("3.00"),
                )
            ],
        )
        output = await attribution_skill.run(attribution_input)
        data = output.model_dump(mode="json")
        # The increase is an explicitly scripted demo proposal that activates
        # the graph's conditional budget review; it is not an attribution rule.
        data["budget_recommendation"] = {
            "increase": True,
            "current_budget": 1000,
            "recommended_budget": 1100,
            "reason": "演示用的下一周期预算申请，须经人工确认",
        }
        return {"data": data, "token_usage": {"total_tokens": 0}}

    async def creator_review_runner(_context: dict[str, Any]) -> dict[str, Any]:
        return {
            "data": {
                "creator": "Demo Creator @tokyo_daily",
                "scorecard": {"content_quality": 0.88, "compliance": 1.0, "match": 0.91, "history": 0.84},
                "conclusion": "approved",
                "implementation": "demo mock",
            },
            "token_usage": {"total_tokens": 0},
        }

    async def settlement_runner(_context: dict[str, Any]) -> dict[str, Any]:
        return {
            "data": {
                "creator": "Demo Creator @tokyo_daily",
                "amount": "500.00",
                "currency": "USD",
                "deliverables_received": "2/2",
                "exceptions": [],
                "status": "ready_for_review",
                "implementation": "demo mock",
            },
            "token_usage": {"total_tokens": 0},
        }

    async def weekly_report_runner(_context: dict[str, Any]) -> dict[str, Any]:
        markdown, _summary = _weekly_report(metric_rows, tenant_name=tenant_name)
        return {"data": {"markdown": markdown}, "token_usage": {"total_tokens": 0}}

    registry = {
        "material_generate": material_runner,
        "ab_test_plan": plan_runner,
        "attribution": attribution_runner,
        "creator_review": creator_review_runner,
        "settlement": settlement_runner,
        "weekly_report": weekly_report_runner,
    }
    run_id = f"demo-{uuid.uuid4().hex[:10]}"
    graph = create_material_growth_graph(checkpointer=MemorySaver(), skill_registry=registry)
    config = {"configurable": {"thread_id": run_id}}
    state = initial_state(
        run_id=run_id,
        tenant_id=TENANT_ID,
        task_context={"demo_mode": True, "campaign_id": CAMPAIGN_ID},
    )

    LOGGER.info("[3/8] HITL 素材审核 — 等待审核，演示将采纳前两个变体并驳回第三个")
    paused = await graph.ainvoke(state, config)
    if not paused.get("__interrupt__"):
        raise DemoError("工作流未在素材审核节点中断，请检查 hitl_creative_review 图节点。")
    creative_interrupt = paused["__interrupt__"][0].value
    LOGGER.info("    中断节点：%s；生成素材：3；模拟采纳：2；模拟驳回：1", creative_interrupt["node"])
    paused = await graph.ainvoke(
        Command(
            resume={
                "action": "approve",
                "payload": {
                    "reviewer": "demo-operator",
                    "approved_variant_ids": ["creative-1", "creative-2"],
                    "rejected_variant_ids": ["creative-3"],
                },
            }
        ),
        config,
    )

    _log(4, "A/B 测试排期", "对 2 个采纳素材生成测试矩阵、组预算和 7 天排期")
    plan_data = paused["artifacts"]["ab_test_plan"]
    LOGGER.info(
        "    分组=%d；日程行=%d；总预算=%s %s",
        len(plan_data["test_matrix"]),
        len(plan_data["schedule"]),
        plan_data["total_budget"],
        plan_data["currency"],
    )

    _log(5, "模拟指标回收与归因", f"注入 {len(metric_rows)} 条指标；运行 YAML 规则引擎")
    attribution_data = paused["artifacts"]["data_collect"]
    anomaly_types = sorted({row["anomaly_type"] for row in attribution_data["anomalies"]})
    LOGGER.info("    异常数=%d；类型=%s", len(attribution_data["anomalies"]), ", ".join(anomaly_types))

    LOGGER.info("[6/8] HITL 预算调整 — 归因阶段提出预算申请，等待人工确认")
    budget_interrupt = paused["__interrupt__"][0].value
    recommendation = attribution_data["budget_recommendation"]
    LOGGER.info(
        "    %s：%s → %s USD；演示自动模拟 approve",
        budget_interrupt["node"],
        recommendation["current_budget"],
        recommendation["recommended_budget"],
    )
    paused = await graph.ainvoke(
        Command(
            resume={
                "action": "approve",
                "payload": {
                    "reviewer": "demo-operator",
                    "approved_budget": recommendation["recommended_budget"],
                },
            }
        ),
        config,
    )

    _log(7, "达人审核与结算清单", "creator_review 和 settlement 以本地 mock Skill 执行")
    creator = paused["artifacts"]["creator_review"]
    settlement = paused["artifacts"]["settlement"]
    LOGGER.info("    达人结论=%s；结算金额=%s %s；异常=%d", creator["conclusion"], settlement["amount"], settlement["currency"], len(settlement["exceptions"]))

    _log(8, "周报与六维评测", "套用周报 Markdown 模板，基于本次素材输出计算演示分数")
    report_data = paused["artifacts"]["report"]
    LOGGER.info("\n%s", report_data["markdown"])

    skill_scores = material_skill.evaluate(creative_output)
    skill_scores["human_adoption"] = 2 / 3
    score_row = {
        "task_success": 1.0,
        "schema_compliance": 1.0,
        "factuality": skill_scores["factuality"],
        "human_adoption": skill_scores["human_adoption"],
        "badcase_rate": 0.0,
        "latency_ms": skill_scores["latency_ms"],
        "token_cost_usd": skill_scores["token_cost"],
    }
    gates = scorecard([score_row], token_price_configured=True)
    LOGGER.info("六维评测（单条本地 mock 演示样本；不是离线基准集评测）：")
    score_names = (
        ("task_success", "任务成功率"),
        ("schema_compliance", "结构合规率"),
        ("factuality", "事实准确率"),
        ("human_adoption", "人工采纳率"),
        ("latency_ms", "延迟"),
        ("token_cost", "Token 成本"),
    )
    for key, label in score_names:
        value = skill_scores[key]
        display = f"{value:.1%}" if key not in {"latency_ms", "token_cost"} else f"{value:.2f}"
        unit = " ms" if key == "latency_ms" else (" USD" if key == "token_cost" else "")
        LOGGER.info("    %-12s %s%s", label, display, unit)
    p0 = gates["tiers"]["P0"]
    LOGGER.info("    P0 门槛：%s；未通过项：%s", p0["status"], ", ".join(key for key, passed in p0["checks"].items() if passed is False) or "无")
    LOGGER.info("    额外 badcase_rate：%.1f%%；本次演示数据非正式评测结论。", score_row["badcase_rate"] * 100)

    run_artifact = {
        "run_id": run_id,
        "brief": {
            "selling_point": args.selling_point,
            "market": args.market,
            "language": args.language,
            "platform": args.platform,
        },
        "creative_generation": variants,
        "creative_review": {
            "action": "approve",
            "approved_variant_ids": ["creative-1", "creative-2"],
            "rejected_variant_ids": ["creative-3"],
        },
        "ab_test_plan": plan_data,
        "metrics": [row.model_dump(mode="json") for row in metric_rows],
        "attribution": attribution_data,
        "budget_review": paused["artifacts"]["budget_review"],
        "creator_review": creator,
        "settlement": settlement,
        "weekly_report": report_data["markdown"],
        "evaluation": {"scores": score_row, "gates": gates},
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    json_path = args.output_dir / "latest.json"
    markdown_path = args.output_dir / "latest.md"
    json_path.write_text(json.dumps(run_artifact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_sections = [
        f"# Growth Agent Demo Run\n\nRun ID: `{run_id}`\n\n## 输入 Brief\n\n{json.dumps(run_artifact['brief'], ensure_ascii=False, indent=2)}",
        "## 素材变体\n\n" + "\n\n".join(
            f"### 变体 {index}\n\n**文案**\n\n{variant['copy']}\n\n**脚本**\n\n{variant['script']}\n\n**分镜**\n\n```json\n{json.dumps(variant['storyboard'], ensure_ascii=False, indent=2)}\n```"
            for index, variant in enumerate(variants["variants"], start=1)
        ),
        "## 人工审核\n\n采纳：creative-1、creative-2；驳回：creative-3。",
        f"## A/B 测试排期\n\n```json\n{json.dumps(plan_data, ensure_ascii=False, indent=2)}\n```",
        f"## 指标与归因\n\n异常类型：{', '.join(anomaly_types)}\n\n```json\n{json.dumps(attribution_data, ensure_ascii=False, indent=2)}\n```",
        f"## 预算审核\n\n```json\n{json.dumps(run_artifact['budget_review'], ensure_ascii=False, indent=2)}\n```",
        f"## 达人审核与结算（Mock）\n\n```json\n{json.dumps({'creator_review': creator, 'settlement': settlement}, ensure_ascii=False, indent=2)}\n```",
        f"## 周报\n\n{report_data['markdown']}",
        f"## 评测摘要（单次演示样本，不代表正式评测）\n\n- P0：{p0['status']}\n- 人工采纳率：{score_row['human_adoption']:.1%}\n- 其他得分和门槛见 `latest.json`。",
    ]
    markdown_path.write_text("\n\n---\n\n".join(markdown_sections) + "\n", encoding="utf-8")
    LOGGER.info("演示产物已保存：%s 和 %s", markdown_path, json_path)

    if paused.get("node_status", {}).get("report") != "completed":
        raise DemoError("工作流没有完成 report 节点。")
    LOGGER.info("演示闭环完成；workflow run_id=%s", run_id)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        asyncio.run(run_demo(_arguments()))
        return 0
    except DemoError as exc:
        LOGGER.error("演示无法继续：%s", exc)
        return 1
    except Exception as exc:
        LOGGER.error("演示运行失败（%s）：%s", type(exc).__name__, exc)
        LOGGER.error("请从 growth-agent/ 目录运行 python scripts/demo.py，并确认 backend 依赖已安装。")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
