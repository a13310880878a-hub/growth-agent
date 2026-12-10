"""Six-dimension evaluation rubric and P0/P1 operational gates."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil
from typing import Any

from app.core.config import settings


@dataclass(frozen=True)
class MetricRule:
    """Aggregate threshold for one scorecard dimension."""

    direction: str
    threshold: float

    def passed(self, value: float) -> bool:
        return value >= self.threshold if self.direction == "min" else value <= self.threshold


QUALITY_RULES = {
    "task_success": MetricRule("min", 0.85),
    "schema_compliance": MetricRule("min", 0.90),
    "factuality": MetricRule("min", 0.90),
    "human_adoption": MetricRule("min", 0.80),
    "badcase_rate": MetricRule("max", 0.15),
}

PERFORMANCE_TIERS = {
    "P0": {"latency_ms_p95": settings.eval_p0_latency_ms, "token_cost_usd_avg": settings.eval_p0_token_cost_usd},
    "P1": {"latency_ms_p95": settings.eval_p1_latency_ms, "token_cost_usd_avg": settings.eval_p1_token_cost_usd},
}


def percentile(values: list[float], quantile: float) -> float:
    """Return nearest-rank percentile; empty series yields zero."""

    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, ceil(quantile * len(ordered)) - 1)
    return ordered[index]


def scorecard(
    rows: list[dict[str, Any]],
    *,
    token_price_configured: bool,
    blocked_reason: str | None = None,
) -> dict[str, Any]:
    """Aggregate sample results and evaluate quality, P0, and P1 criteria."""

    scored_rows = [row for row in rows if row.get("status") != "blocked"]
    metrics: dict[str, float | None] = {}
    for metric in QUALITY_RULES:
        values = [float(row[metric]) for row in scored_rows if row.get(metric) is not None]
        metrics[metric] = (sum(values) / len(values)) if values else None
    metrics["latency_ms_p95"] = (
        percentile([float(row.get("latency_ms", 0.0)) for row in scored_rows], 0.95)
        if scored_rows
        else None
    )
    cost_values = [float(row.get("token_cost_usd", 0.0)) for row in scored_rows]
    metrics["token_cost_usd_avg"] = sum(cost_values) / len(cost_values) if cost_values else None
    rule_results: dict[str, bool | None] = {}
    for name, rule in QUALITY_RULES.items():
        value = metrics[name]
        rule_results[name] = rule.passed(value) if value is not None else None
    quality_pass = None if blocked_reason or not scored_rows else all(bool(value) for value in rule_results.values())

    tier_results: dict[str, dict[str, Any]] = {}
    for tier, thresholds in PERFORMANCE_TIERS.items():
        latency_pass = (
            metrics["latency_ms_p95"] <= thresholds["latency_ms_p95"]
            if metrics["latency_ms_p95"] is not None
            else None
        )
        cost_pass = (
            metrics["token_cost_usd_avg"] <= thresholds["token_cost_usd_avg"]
            if metrics["token_cost_usd_avg"] is not None
            else None
        )
        checks = {**rule_results, "latency_ms_p95": latency_pass, "token_cost_usd_avg": cost_pass}
        if blocked_reason:
            checks["provider_quota"] = False
            status = "blocked"
        elif not token_price_configured:
            checks["token_cost_usd_avg"] = None
            status = "blocked"
        else:
            status = "passed" if all(checks.values()) else "failed"
        tier_results[tier] = {
            "status": status,
            "passed": status == "passed",
            "checks": checks,
            "thresholds": {**thresholds, **{key: rule.threshold for key, rule in QUALITY_RULES.items()}},
        }

    return {
        "case_count": len(rows),
        "scored_case_count": len(scored_rows),
        "metrics": metrics,
        "quality_checks": rule_results,
        "quality_pass": quality_pass,
        "tiers": tier_results,
        "token_price_configured": token_price_configured,
        "blocked_reason": blocked_reason,
    }
