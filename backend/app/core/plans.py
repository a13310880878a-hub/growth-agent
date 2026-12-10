"""Public plan catalog and suggested launch pricing."""

from typing import Any

PLAN_CATALOG: dict[str, dict[str, Any]] = {
    "trial": {
        "name": "试用版", "price_monthly_minor": 0, "currency": "CNY", "seat_limit": 3,
        "workflow_limit_monthly": 20, "creative_limit_monthly": 60, "trial_days": 14,
        "features": ["完整闭环体验", "最多 3 位成员", "每月 20 次工作流", "每月 60 份素材"],
    },
    "starter": {
        "name": "基础版", "price_monthly_minor": 69900, "currency": "CNY", "seat_limit": 3,
        "workflow_limit_monthly": 100, "creative_limit_monthly": 300, "trial_days": 0,
        "features": ["最多 3 位成员", "每月 100 次工作流", "每月 300 份素材", "邮件支持"],
    },
    "growth": {
        "name": "团队版", "price_monthly_minor": 199900, "currency": "CNY", "seat_limit": 10,
        "workflow_limit_monthly": 500, "creative_limit_monthly": 2000, "trial_days": 0,
        "features": ["最多 10 位成员", "每月 500 次工作流", "每月 2,000 份素材", "优先支持"],
    },
    "enterprise": {
        "name": "企业版", "price_monthly_minor": None, "currency": "CNY", "seat_limit": None,
        "workflow_limit_monthly": None, "creative_limit_monthly": None, "trial_days": 0,
        "features": ["自定义成员与用量", "专属部署及集成方案", "联系团队报价"],
    },
}


def public_plan_catalog() -> list[dict[str, Any]]:
    """Return JSON-safe plan descriptions for the UI."""
    return [{"code": code, **details} for code, details in PLAN_CATALOG.items()]
