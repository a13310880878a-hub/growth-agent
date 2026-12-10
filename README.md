# Growth Agent

AI 创作者素材与出海投放增长 Agent MVP。通过素材生成、人工审核、A/B 测试、指标归因、达人审核和结算，演示一次增长运营闭环。

## 从哪里开始

| 要做什么 | 从哪里开始 |
| --- | --- |
| 查找前后端代码、工作流、评测数据和报告 | [项目导览](docs/PROJECT_GUIDE.md) |
| 运行端到端演示、准备客户讲解 | [演示指南](docs/DEMO.md) |
| 管理账户、成员、订阅和 API Key | [账户与订阅](docs/ACCOUNT_BILLING.md) |
| 查看开发约定 | [AGENTS.md](AGENTS.md) |
| 创建推广 Brief | 启动服务后打开 <http://localhost:3000/brief> |

当前演示以 mock/fixture 为主。脚本不连接真实广告平台，也不会修改真实投放预算；达人审核和结算使用 mock 输出。演示指标和简历口径不应当作真实业务效果。

## 技术组成

| 部分 | 技术 / 用途 |
| --- | --- |
| Backend | Python 3.11、FastAPI、LangGraph、SQLAlchemy 2.0、Alembic |
| Data | PostgreSQL + pgvector、Redis |
| Frontend | Next.js App Router、TanStack Query |
| Runtime | Docker Compose |

## 快速启动

需要 Docker Desktop（含 Docker Compose）。

```bash
cp .env.example .env
openssl rand -hex 32
# 把上一步生成的随机值填入 .env 的 AUTH_TOKEN_SECRET
docker compose up --build
```

账户页面为 `/settings`。当前套餐账单尚未接入真实支付渠道，选择套餐不会扣款。

服务地址：

- 前端：<http://localhost:3000>
- API 健康检查：<http://localhost:8000/healthz>
- PostgreSQL：`localhost:5432`
- Redis：`localhost:6379`

`/healthz` 返回 `{"status":"ok"}`。Compose 首次启动会构建 backend 和 frontend 镜像并等待 PostgreSQL、Redis 健康。

Compose 默认启用 demo 数据播种：3 家试点客户、30 天、TK/Google/Meta 各平台素材指标。可在 `backend/` 下运行 `python -m app.integrations.generate_fixtures` 重新生成 fixtures 并更新数据库。核心运营接口：

- `GET /api/dashboard/overview`
- `GET /api/dashboard/metrics?tenant_id=1&date_range=last_30_days`
- `GET /api/dashboard/badcases?tenant_id=1`
- `GET /api/dashboard/okr`
- `POST /api/attribution/run?tenant_id=1`
- `POST /api/reports/weekly?tenant_id=1`
- `GET /api/reports/weekly/latest?tenant_id=1`

## Skill evaluation

The evaluation harness has 10 JSONL cases per implemented Skill in
`backend/app/eval/datasets/`. Run a Skill against a prompt version from the
`backend/` directory:

```bash
python -m app.eval.runner --skill material_generate --prompt-version v2
```

Compare prompt versions on the same dataset with
`python -m app.eval.runner --skill material_generate --compare-prompt-versions v1,v2`.
Markdown and HTML reports are written to `backend/eval_reports/`. Configure
`LLM_COST_PER_1K_TOKENS_USD` to enable token-cost P0/P1 gating; without a price,
the reports mark those gates blocked instead of treating unknown spend as zero.

停止服务：

```bash
docker compose down
```

需要重置本地数据库数据时运行 `docker compose down -v`。

## 环境变量

从 `.env.example` 复制 `.env`。首次启动前，将 `TENANT_API_KEYS` 中示例值替换成随机长密钥；格式为 JSON 对象，键是租户 ID、值是该租户的 API Key。每个客户在工作台右上角通过“API Key”输入自己的密钥。未配置密钥的 `/api/*` 请求会返回 401。`OPENAI_API_KEY` 可在尚未使用 LLM 功能时留空；数据库、Redis 的容器连接地址由 Compose 注入 backend。

## Backend 开发

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e .
uvicorn app.main:app --reload
```
