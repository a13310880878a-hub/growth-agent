"""Tenant-scoped database models for campaign growth workflows."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Tenant(TimestampMixin, Base):
    """Customer account that owns all tenant-scoped growth data."""

    __tablename__ = "tenants"

    tenant_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    plan_type: Mapped[str] = mapped_column(String(20), nullable=False, default="trial")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (CheckConstraint("plan_type IN ('trial', 'paid')", name="ck_tenants_plan_type"),)


class User(TimestampMixin, Base):
    """A person who can sign in and belong to one or more customer workspaces."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class TenantMembership(TimestampMixin, Base):
    """A user's role and access status inside a customer workspace."""

    __tablename__ = "tenant_memberships"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="member")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="uq_tenant_membership_user"),
        CheckConstraint("role IN ('owner', 'admin', 'member')", name="ck_tenant_membership_role"),
    )


class TenantInvitation(TimestampMixin, Base):
    """A time-limited, single-use invitation for a person to join a workspace."""

    __tablename__ = "tenant_invitations"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="member")
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    invited_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TenantApiKey(TimestampMixin, Base):
    """A revocable tenant API credential stored only as a one-way hash."""

    __tablename__ = "tenant_api_key_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Subscription(TimestampMixin, Base):
    """The selected plan, billing period, and payment state for a tenant."""

    __tablename__ = "subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    plan_code: Mapped[str] = mapped_column(String(40), nullable=False, default="trial")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="trialing")
    billing_period: Mapped[str] = mapped_column(String(20), nullable=False, default="monthly")
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    current_period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    payment_provider: Mapped[str] = mapped_column(String(40), nullable=False, default="manual")
    external_customer_id: Mapped[str | None] = mapped_column(String(200))
    external_subscription_id: Mapped[str | None] = mapped_column(String(200))


class BillingInvoice(TimestampMixin, Base):
    """A subscription charge record that can be reconciled with a payment provider."""

    __tablename__ = "billing_invoices"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    subscription_id: Mapped[int | None] = mapped_column(ForeignKey("subscriptions.id", ondelete="SET NULL"))
    invoice_number: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="CNY")
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="draft")
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    external_invoice_id: Mapped[str | None] = mapped_column(String(200))


class Campaign(TimestampMixin, Base):
    """A tenant's paid acquisition campaign on a supported ad platform."""

    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    platform: Mapped[str] = mapped_column(String(20), nullable=False)
    budget: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    audience: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")

    __table_args__ = (CheckConstraint("platform IN ('TK', 'Google', 'Meta')", name="ck_campaigns_platform"),)


class Creative(TimestampMixin, Base):
    """A generated or manually authored advertising creative and its version."""

    __tablename__ = "creatives"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    selling_points: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    market: Mapped[str] = mapped_column(String(100), nullable=False)
    language: Mapped[str] = mapped_column(String(50), nullable=False)
    script: Mapped[str | None] = mapped_column(Text)
    copy: Mapped[str | None] = mapped_column(Text)
    storyboard: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    source_skill: Mapped[str | None] = mapped_column(String(120))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class ABTest(TimestampMixin, Base):
    """An experiment schedule and decision thresholds for campaign variants."""

    __tablename__ = "ab_tests"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), index=True)
    test_matrix: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    thresholds: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")


class MetricSnapshot(TimestampMixin, Base):
    """Daily attributed performance metrics for a creative in a campaign."""

    __tablename__ = "metric_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    creative_id: Mapped[int] = mapped_column(ForeignKey("creatives.id", ondelete="CASCADE"), index=True)
    campaign_id: Mapped[int] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), index=True)
    date: Mapped[date] = mapped_column(Date, nullable=False)
    cpi: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    cvr: Mapped[Decimal | None] = mapped_column(Numeric(8, 5))
    roi: Mapped[Decimal | None] = mapped_column(Numeric(10, 5))
    retention_d1: Mapped[Decimal | None] = mapped_column(Numeric(8, 5))
    spend: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))

    __table_args__ = (UniqueConstraint("creative_id", "date", name="uq_metric_snapshots_creative_date"),)


class Creator(TimestampMixin, Base):
    """A creator available for a tenant's influencer partnerships."""

    __tablename__ = "creators"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    platform: Mapped[str] = mapped_column(String(30), nullable=False)
    platform_creator_id: Mapped[str | None] = mapped_column(String(200))
    follower_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tier: Mapped[str] = mapped_column(String(30), nullable=False)
    language: Mapped[str] = mapped_column(String(50), nullable=False)
    historical_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))


class CreatorTask(TimestampMixin, Base):
    """A creator brief, assignment, and delivery tracking record."""

    __tablename__ = "creator_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    creator_id: Mapped[int] = mapped_column(ForeignKey("creators.id", ondelete="CASCADE"), index=True)
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("campaigns.id", ondelete="SET NULL"))
    brief: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    deliverables: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")


class ReviewRecord(TimestampMixin, Base):
    """Human or automated review decision for a creator or creative."""

    __tablename__ = "review_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    object_type: Mapped[str] = mapped_column(String(20), nullable=False)
    object_id: Mapped[int] = mapped_column(Integer, nullable=False)
    scorecard: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    conclusion: Mapped[str] = mapped_column(String(30), nullable=False)
    reviewer: Mapped[str | None] = mapped_column(String(200))
    hitl_node: Mapped[str | None] = mapped_column(String(120))

    __table_args__ = (CheckConstraint("object_type IN ('creator', 'creative')", name="ck_review_records_object_type"),)


class Settlement(TimestampMixin, Base):
    """Creator partnership settlement statement and exception record."""

    __tablename__ = "settlements"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    creator_task_id: Mapped[int] = mapped_column(ForeignKey("creator_tasks.id", ondelete="RESTRICT"), index=True)
    partnership: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    delivery_data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    exceptions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")


class WorkflowRun(TimestampMixin, Base):
    """A persisted execution of a named orchestration graph."""

    __tablename__ = "workflow_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    graph_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    current_node: Mapped[str | None] = mapped_column(String(120))
    state: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class EvalCase(TimestampMixin, Base):
    """A tenant-owned evaluation input, expected result, and rubric reference."""

    __tablename__ = "eval_cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    input_data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    expected_output: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    rubric: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class EvalRun(TimestampMixin, Base):
    """Results and aggregate scores from running evaluation cases."""

    __tablename__ = "eval_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    eval_case_id: Mapped[int | None] = mapped_column(ForeignKey("eval_cases.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    scores: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BadCase(TimestampMixin, Base):
    """A reproducible failure collected for skill and workflow improvement."""

    __tablename__ = "bad_cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    raw_input: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    error_type: Mapped[str] = mapped_column(String(120), nullable=False)
    expected_output: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    skill_name: Mapped[str | None] = mapped_column(String(120))
    reproduction_status: Mapped[str] = mapped_column(String(30), nullable=False, default="new")


class WeeklyReport(TimestampMixin, Base):
    """Stored Markdown and metric summary for a tenant's weekly report."""

    __tablename__ = "weekly_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.tenant_id", ondelete="CASCADE"), index=True)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    content_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(20), nullable=False, default="manual")

    __table_args__ = (
        UniqueConstraint("tenant_id", "period_start", "period_end", name="uq_weekly_report_tenant_period"),
    )

