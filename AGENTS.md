# Growth Agent

## 项目目标

构建面向 AI 创作者素材与出海投放增长的多租户 Agent。MVP 跑通“素材生成 → A/B 测试排期 → 数据回收归因 → 达人审核 → 结算清单”，支持 HITL 人工审核，并以六维评测体系持续评估质量。

## 目录约定

- `backend/app/core/`：集中管理配置、日志和 LLM client。
- `backend/app/db/`：SQLAlchemy 模型、session 与数据库基础设施；迁移放在 `backend/alembic/`。
- `backend/app/memory/`：短期和长期记忆。
- `backend/app/orchestrator/`：LangGraph、节点、状态和 HITL。
- `backend/app/skills/<skill_name>/`：每项 Skill 独立为子包。
- `backend/app/integrations/`：外部平台连接器；开发时优先提供 mock。
- `backend/app/eval/`：评测运行器和评分规则。评测数据集放在 `backend/app/eval/datasets/`，生成的报告写入 `backend/eval_reports/`。
- `backend/app/api/`：FastAPI routers。
- `frontend/`：Next.js 前端。

每个 Python 包都放置 `__init__.py`。所有运行配置集中在 `backend/app/core/config.py`，从环境变量或 `.env` 读取；不得在业务代码中硬编码密钥或环境地址。

每个 Skill 必须实现统一接口：`async def run(input: SkillInput, context: SkillContext) -> SkillResult`。输入、上下文和输出使用明确的类型（优先 Pydantic 模型）；Skill 不直接管理 HTTP 请求或全局数据库 session。

## 启动命令

```bash
cp .env.example .env
docker compose up --build
```

API 健康检查：`http://localhost:8000/healthz`；Next.js 前端：`http://localhost:3000`。停止服务运行 `docker compose down`；清理本地数据库卷运行 `docker compose down -v`。

本地运行 backend：

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e .
uvicorn app.main:app --reload
```

## 代码风格

- Python 3.11，使用 Black 格式化、Ruff 检查；提交前运行 `black backend/app` 和 `ruff check backend/app`。
- 使用类型注解、简明 docstring 和可测试的小函数；异步 I/O 使用 async API。
- 数据库变更必须通过 Alembic migration；模型和迁移保持一致。
- 外部集成必须可替换为 mock；不得在日志中输出密钥或个人敏感信息。

## 提交规范

提交标题使用 Conventional Commits：`feat:`、`fix:`、`docs:`、`refactor:`、`test:`、`chore:`。一个提交聚焦一项改动；数据库 schema 变更需包含迁移文件。
