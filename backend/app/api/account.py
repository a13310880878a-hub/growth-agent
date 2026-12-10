"""Workspace accounts, members, subscriptions, and tenant API credentials."""

from datetime import datetime, timedelta, timezone
import hashlib
import secrets

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.auth import api_key_digest, hash_password, new_api_key, sign_session, verify_password
from app.core.config import settings
from app.core.plans import PLAN_CATALOG, public_plan_catalog
from app.db.models import BillingInvoice, Subscription, Tenant, TenantApiKey, TenantInvitation, TenantMembership, User
from app.db.session import AsyncSessionLocal

router = APIRouter(prefix="/api", tags=["account"])


class RegisterInput(BaseModel):
    workspace_name: str = Field(min_length=2, max_length=200)
    full_name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=5, max_length=320)
    password: str = Field(min_length=12, max_length=200)


class LoginInput(BaseModel):
    email: str
    password: str


class ClaimWorkspaceInput(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=5, max_length=320)
    password: str = Field(min_length=12, max_length=200)


class InviteInput(BaseModel):
    email: str = Field(min_length=5, max_length=320)
    role: str = "member"


class MemberRoleInput(BaseModel):
    role: str


class AcceptInviteInput(BaseModel):
    token: str
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=12, max_length=200)


class ApiKeyInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class PlanSelectionInput(BaseModel):
    plan_code: str


def normalize_email(value: str) -> str:
    email = value.strip().lower()
    if "@" not in email or email.startswith("@") or email.endswith("@"):
        raise HTTPException(status_code=422, detail="请输入有效邮箱地址")
    return email


def current_tenant_id(request: Request) -> int:
    tenant_id = getattr(request.state, "tenant_id", None)
    if not tenant_id:
        raise HTTPException(status_code=401, detail="请先登录")
    return int(tenant_id)


def require_user(request: Request) -> int:
    user_id = getattr(request.state, "user_id", None)
    if not user_id:
        raise HTTPException(status_code=403, detail="此操作需要工作区成员账号登录")
    return int(user_id)


async def require_admin(request: Request, session) -> tuple[int, int]:
    tenant_id = current_tenant_id(request)
    user_id = require_user(request)
    role = await session.scalar(select(TenantMembership.role).where(
        TenantMembership.tenant_id == tenant_id, TenantMembership.user_id == user_id,
        TenantMembership.is_active.is_(True),
    ))
    if role not in {"owner", "admin"}:
        raise HTTPException(status_code=403, detail="只有工作区所有者或管理员可以执行此操作")
    return tenant_id, user_id


@router.get("/account/plans")
async def list_plans() -> dict:
    return {"plans": public_plan_catalog(), "currency_note": "建议价，支付网关接入前不产生扣款。"}


@router.post("/auth/register")
async def register(body: RegisterInput) -> dict:
    email = normalize_email(body.email)
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        if await session.scalar(select(User.id).where(User.email == email)):
            raise HTTPException(status_code=409, detail="该邮箱已注册")
        tenant = Tenant(name=body.workspace_name.strip(), plan_type="trial", is_active=True)
        session.add(tenant)
        await session.flush()
        user = User(email=email, full_name=body.full_name.strip(), password_hash=hash_password(body.password), is_active=True)
        session.add(user)
        await session.flush()
        session.add(TenantMembership(tenant_id=tenant.tenant_id, user_id=user.id, role="owner", is_active=True))
        session.add(Subscription(
            tenant_id=tenant.tenant_id, plan_code="trial", status="trialing", billing_period="monthly",
            amount_minor=0, currency="CNY", current_period_start=now,
            current_period_end=now + timedelta(days=PLAN_CATALOG["trial"]["trial_days"]),
        ))
        await session.commit()
        return {"access_token": sign_session(user.id, tenant.tenant_id), "token_type": "bearer", "tenant_id": tenant.tenant_id, "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": "owner"}, "workspace": {"id": tenant.tenant_id, "name": tenant.name}}


@router.post("/auth/login")
async def login(body: LoginInput) -> dict:
    email = normalize_email(body.email)
    async with AsyncSessionLocal() as session:
        user = await session.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
        if user is None or not verify_password(body.password, user.password_hash):
            raise HTTPException(status_code=401, detail="邮箱或密码不正确")
        membership = await session.scalar(select(TenantMembership).where(TenantMembership.user_id == user.id, TenantMembership.is_active.is_(True)).order_by(TenantMembership.id).limit(1))
        if membership is None:
            raise HTTPException(status_code=403, detail="该账号当前没有可用工作区")
        tenant = await session.get(Tenant, membership.tenant_id)
        return {"access_token": sign_session(user.id, membership.tenant_id), "token_type": "bearer", "tenant_id": membership.tenant_id, "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": membership.role}, "workspace": {"id": tenant.tenant_id, "name": tenant.name}}


@router.post("/auth/claim")
async def claim_workspace(body: ClaimWorkspaceInput, request: Request) -> dict:
    """Let the holder of a tenant's existing API key create its first owner login."""
    tenant_id = current_tenant_id(request)
    email = normalize_email(body.email)
    async with AsyncSessionLocal() as session:
        existing_owner = await session.scalar(select(TenantMembership.id).where(TenantMembership.tenant_id == tenant_id))
        if existing_owner is not None:
            raise HTTPException(status_code=409, detail="工作区已绑定账户，请直接登录或请所有者邀请你")
        user = await session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email, full_name=body.full_name.strip(), password_hash=hash_password(body.password), is_active=True)
            session.add(user)
            await session.flush()
        elif not user.is_active or not verify_password(body.password, user.password_hash):
            raise HTTPException(status_code=409, detail="邮箱已被其他账户使用")
        session.add(TenantMembership(tenant_id=tenant_id, user_id=user.id, role="owner", is_active=True))
        now = datetime.now(timezone.utc)
        if not await session.scalar(select(Subscription.id).where(Subscription.tenant_id == tenant_id)):
            session.add(Subscription(tenant_id=tenant_id, plan_code="trial", status="trialing", amount_minor=0, currency="CNY", current_period_start=now, current_period_end=now + timedelta(days=14)))
        await session.commit()
        tenant = await session.get(Tenant, tenant_id)
        return {"access_token": sign_session(user.id, tenant_id), "token_type": "bearer", "tenant_id": tenant_id, "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": "owner"}, "workspace": {"id": tenant.tenant_id, "name": tenant.name}}


@router.post("/auth/invitations/accept")
async def accept_invitation(body: AcceptInviteInput) -> dict:
    digest = hashlib.sha256(body.token.encode()).hexdigest()
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as session:
        invitation = await session.scalar(select(TenantInvitation).where(TenantInvitation.token_hash == digest))
        if invitation is None or invitation.accepted_at is not None or invitation.expires_at <= now:
            raise HTTPException(status_code=400, detail="邀请链接无效或已过期")
        user = await session.scalar(select(User).where(User.email == invitation.email))
        if user is None:
            user = User(email=invitation.email, full_name=body.full_name.strip(), password_hash=hash_password(body.password), is_active=True)
            session.add(user)
            await session.flush()
        elif not user.is_active or not verify_password(body.password, user.password_hash):
            raise HTTPException(status_code=403, detail="该邮箱已有账户，请输入该账户当前密码确认身份")
        membership = await session.scalar(select(TenantMembership.id).where(TenantMembership.tenant_id == invitation.tenant_id, TenantMembership.user_id == user.id))
        if membership:
            raise HTTPException(status_code=409, detail="该账号已是工作区成员")
        session.add(TenantMembership(tenant_id=invitation.tenant_id, user_id=user.id, role=invitation.role, is_active=True))
        invitation.accepted_at = now
        await session.commit()
        return {"access_token": sign_session(user.id, invitation.tenant_id), "token_type": "bearer", "tenant_id": invitation.tenant_id, "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": invitation.role}}


@router.get("/account/me")
async def account_me(request: Request) -> dict:
    user_id = require_user(request)
    tenant_id = current_tenant_id(request)
    async with AsyncSessionLocal() as session:
        user = await session.get(User, user_id)
        tenant = await session.get(Tenant, tenant_id)
        membership = await session.scalar(select(TenantMembership).where(TenantMembership.user_id == user_id, TenantMembership.tenant_id == tenant_id, TenantMembership.is_active.is_(True)))
        return {"user": {"id": user.id, "email": user.email, "full_name": user.full_name}, "workspace": {"id": tenant.tenant_id, "name": tenant.name}, "role": membership.role}


@router.get("/account/members")
async def list_members(request: Request) -> dict:
    tenant_id = current_tenant_id(request)
    require_user(request)
    async with AsyncSessionLocal() as session:
        rows = (await session.execute(select(User, TenantMembership).join(TenantMembership, User.id == TenantMembership.user_id).where(TenantMembership.tenant_id == tenant_id).order_by(TenantMembership.created_at))).all()
        return {"members": [{"id": user.id, "membership_id": membership.id, "email": user.email, "full_name": user.full_name, "role": membership.role, "is_active": membership.is_active, "joined_at": membership.created_at.isoformat()} for user, membership in rows]}


@router.patch("/account/members/{member_id}")
async def update_member(member_id: int, body: MemberRoleInput, request: Request) -> dict:
    if body.role not in {"admin", "member"}:
        raise HTTPException(status_code=422, detail="成员角色必须为 admin 或 member")
    async with AsyncSessionLocal() as session:
        tenant_id, _ = await require_admin(request, session)
        if getattr(request.state, "role", None) != "owner":
            raise HTTPException(status_code=403, detail="只有工作区所有者可以修改角色")
        member = await session.scalar(select(TenantMembership).where(TenantMembership.id == member_id, TenantMembership.tenant_id == tenant_id))
        if member is None or member.role == "owner":
            raise HTTPException(status_code=404, detail="成员不存在或不能修改所有者角色")
        member.role = body.role
        await session.commit()
        return {"id": member.id, "role": member.role}


@router.delete("/account/members/{member_id}")
async def remove_member(member_id: int, request: Request) -> dict:
    async with AsyncSessionLocal() as session:
        tenant_id, user_id = await require_admin(request, session)
        member = await session.scalar(select(TenantMembership).where(TenantMembership.id == member_id, TenantMembership.tenant_id == tenant_id))
        if member is None or member.role == "owner" or member.user_id == user_id:
            raise HTTPException(status_code=404, detail="成员不存在或不能移除此成员")
        if getattr(request.state, "role", None) != "owner" and member.role == "admin":
            raise HTTPException(status_code=403, detail="只有所有者可以移除管理员")
        member.is_active = False
        await session.commit()
        return {"status": "removed", "id": member_id}


@router.post("/account/invitations")
async def create_invitation(body: InviteInput, request: Request) -> dict:
    if body.role not in {"admin", "member"}:
        raise HTTPException(status_code=422, detail="邀请角色必须为 admin 或 member")
    tenant_id = current_tenant_id(request)
    email = normalize_email(body.email)
    async with AsyncSessionLocal() as session:
        tenant_id, user_id = await require_admin(request, session)
        existing_membership = await session.scalar(select(TenantMembership.id).join(User, User.id == TenantMembership.user_id).where(
            TenantMembership.tenant_id == tenant_id, TenantMembership.is_active.is_(True), User.email == email,
        ))
        pending_invitation = await session.scalar(select(TenantInvitation.id).where(
            TenantInvitation.tenant_id == tenant_id, TenantInvitation.email == email,
            TenantInvitation.accepted_at.is_(None), TenantInvitation.expires_at > datetime.now(timezone.utc),
        ))
        if existing_membership or pending_invitation:
            raise HTTPException(status_code=409, detail="该邮箱已是成员或已有待处理邀请")
        subscription = await session.scalar(select(Subscription).where(
            Subscription.tenant_id == tenant_id,
            Subscription.status.in_(["trialing", "active"]),
        ).order_by(Subscription.id.desc()).limit(1))
        plan = PLAN_CATALOG.get(subscription.plan_code if subscription else "trial", PLAN_CATALOG["trial"])
        count = await session.scalar(select(func.count()).select_from(TenantMembership).where(TenantMembership.tenant_id == tenant_id, TenantMembership.is_active.is_(True)))
        pending_count = await session.scalar(select(func.count()).select_from(TenantInvitation).where(
            TenantInvitation.tenant_id == tenant_id, TenantInvitation.accepted_at.is_(None),
            TenantInvitation.expires_at > datetime.now(timezone.utc),
        ))
        if plan["seat_limit"] is not None and count + pending_count >= plan["seat_limit"]:
            raise HTTPException(status_code=403, detail=f"当前套餐最多 {plan['seat_limit']} 位成员，请升级套餐")
        token = secrets.token_urlsafe(32)
        session.add(TenantInvitation(tenant_id=tenant_id, email=email, role=body.role,
            token_hash=hashlib.sha256(token.encode()).hexdigest(), invited_by_user_id=user_id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=7)))
        await session.commit()
        return {"email": email, "role": body.role, "expires_in_days": 7, "invite_url": f"{settings.frontend_base_url}/invite?token={token}"}


@router.get("/account/keys")
async def list_api_keys(request: Request) -> dict:
    async with AsyncSessionLocal() as session:
        tenant_id, _ = await require_admin(request, session)
        rows = (await session.scalars(select(TenantApiKey).where(TenantApiKey.tenant_id == tenant_id).order_by(TenantApiKey.created_at.desc()))).all()
        return {"keys": [{"id": item.id, "name": item.name, "prefix": item.key_prefix, "created_at": item.created_at.isoformat(), "last_used_at": item.last_used_at.isoformat() if item.last_used_at else None, "revoked": item.revoked_at is not None} for item in rows]}


@router.post("/account/keys")
async def create_api_key(body: ApiKeyInput, request: Request) -> dict:
    async with AsyncSessionLocal() as session:
        tenant_id, _ = await require_admin(request, session)
        key = new_api_key()
        record = TenantApiKey(tenant_id=tenant_id, name=body.name.strip(), key_prefix=key[:16], key_hash=api_key_digest(key))
        session.add(record)
        await session.flush()
        await session.commit()
        return {"id": record.id, "name": body.name.strip(), "api_key": key, "message": "此密钥只显示一次，请立即复制并安全保存。"}


@router.delete("/account/keys/{key_id}")
async def revoke_api_key(key_id: int, request: Request) -> dict:
    async with AsyncSessionLocal() as session:
        tenant_id, _ = await require_admin(request, session)
        key = await session.scalar(select(TenantApiKey).where(TenantApiKey.id == key_id, TenantApiKey.tenant_id == tenant_id))
        if key is None:
            raise HTTPException(status_code=404, detail="密钥不存在")
        key.revoked_at = datetime.now(timezone.utc)
        await session.commit()
        return {"status": "revoked", "id": key_id}


@router.get("/account/subscription")
async def get_subscription(request: Request) -> dict:
    tenant_id = current_tenant_id(request)
    require_user(request)
    async with AsyncSessionLocal() as session:
        subscription = await session.scalar(select(Subscription).where(Subscription.tenant_id == tenant_id).order_by(Subscription.id.desc()).limit(1))
        invoices = (await session.scalars(select(BillingInvoice).where(BillingInvoice.tenant_id == tenant_id).order_by(BillingInvoice.created_at.desc()).limit(20))).all()
        return {"subscription": None if subscription is None else {"id": subscription.id, "plan_code": subscription.plan_code, "status": subscription.status, "billing_period": subscription.billing_period, "amount_minor": subscription.amount_minor, "currency": subscription.currency, "current_period_start": subscription.current_period_start.isoformat() if subscription.current_period_start else None, "current_period_end": subscription.current_period_end.isoformat() if subscription.current_period_end else None, "cancel_at_period_end": subscription.cancel_at_period_end, "payment_provider": subscription.payment_provider}, "invoices": [{"id": invoice.id, "invoice_number": invoice.invoice_number, "amount_minor": invoice.amount_minor, "currency": invoice.currency, "status": invoice.status, "created_at": invoice.created_at.isoformat()} for invoice in invoices]}


@router.post("/account/subscription/select")
async def select_plan(body: PlanSelectionInput, request: Request) -> dict:
    if body.plan_code not in PLAN_CATALOG or body.plan_code == "trial":
        raise HTTPException(status_code=422, detail="请选择有效的付费套餐")
    tenant_id = current_tenant_id(request)
    async with AsyncSessionLocal() as session:
        await require_admin(request, session)
        if body.plan_code == "enterprise":
            return {"status": "contact_sales", "message": "企业版为定制报价，请联系 Growth Agent 团队。"}
        plan = PLAN_CATALOG[body.plan_code]
        now = datetime.now(timezone.utc)
        amount = plan["price_monthly_minor"]
        subscription = Subscription(tenant_id=tenant_id, plan_code=body.plan_code, status="awaiting_payment", billing_period="monthly", amount_minor=amount, currency=plan["currency"], current_period_start=now, current_period_end=now + timedelta(days=30), payment_provider="manual")
        session.add(subscription)
        await session.flush()
        invoice_number = f"GA-{now:%Y%m%d}-{secrets.token_hex(4).upper()}"
        session.add(BillingInvoice(tenant_id=tenant_id, subscription_id=subscription.id, invoice_number=invoice_number, amount_minor=amount, currency=plan["currency"], status="awaiting_manual_payment", description=f"{plan['name']}月度订阅"))
        await session.commit()
        return {"status": "awaiting_payment", "invoice_number": invoice_number, "amount_minor": amount, "currency": plan["currency"], "message": "套餐和账单已创建；当前未接入支付网关，不会自动扣款。"}


@router.get("/account/invoices")
async def list_invoices(request: Request) -> dict:
    tenant_id = current_tenant_id(request)
    require_user(request)
    async with AsyncSessionLocal() as session:
        rows = (await session.scalars(select(BillingInvoice).where(BillingInvoice.tenant_id == tenant_id).order_by(BillingInvoice.created_at.desc()))).all()
        return {"invoices": [{"id": x.id, "invoice_number": x.invoice_number, "amount_minor": x.amount_minor, "currency": x.currency, "status": x.status, "description": x.description, "created_at": x.created_at.isoformat()} for x in rows]}
