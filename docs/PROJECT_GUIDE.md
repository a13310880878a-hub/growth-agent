# 项目导览

这份导览面向试点客户、演示人员和首次接手项目的开发者。客户演示见[演示指南](DEMO.md)，本地运行方式见 [`README.md`](../README.md)。

## 当前能展示什么

- 用一个卖点生成多条结构化素材变体，并在审核节点暂停等待人工决策。
- 生成 A/B 测试矩阵，回收模拟投放指标并执行归因规则。
- 预算调整经过第二个人工确认节点。
- 展示达人审核、结算清单、周报和六维评测的结果形状。
- 打开 Next.js 看板浏览趋势、工作流、审核、Skills、badcase 和达人页面。

演示脚本为 [`scripts/demo.py`](../scripts/demo.py)。它用确定性的 mock 数据完成流程，不会调用真实广告平台或修改真实预算。达人审核和结算目前以 mock 输出展示；有关简历指标的口径和限制见[演示指南](DEMO.md#简历指标的讲解口径)。

## 服务结构

```text
growth-agent/
├── backend/                 FastAPI 服务、Agent 工作流和数据层
│   ├── app/api/              HTTP 路由
│   ├── app/core/             配置、日志和 LLM client
│   ├── app/db/               SQLAlchemy 模型、session
│   ├── alembic/              数据库迁移
│   ├── app/integrations/     TK、Google、Meta、BI 接口与模拟数据
│   ├── app/memory/           短期和向量长期记忆
│   ├── app/orchestrator/     LangGraph 节点、状态、HITL
│   ├── app/skills/           业务 Skills
│   ├── app/eval/             评测运行器、评分规则与评审提示词
│   │   └── datasets/         素材生成、A/B 测试排期、归因的 JSONL 评测数据集
│   ├── app/reports/          周报生成逻辑和模板
│   ├── tests/                Skill 与端到端工作流测试
│   └── eval_reports/         本地评测报告输出
├── frontend/                 Next.js App Router 客户端
│   ├── app/                  页面路由
│   ├── components/           共享 UI 和图表组件
│   └── lib/                  API 封装、类型和工具函数
├── scripts/demo.py           一键端到端演示
├── docs/                     项目文档
│   ├── PROJECT_GUIDE.md      项目导览与页面入口
│   ├── DEMO.md               演示流程和话术
│   └── ACCOUNT_BILLING.md    账户、成员、订阅和 API Key
├── docker-compose.yml        PostgreSQL、Redis、backend、frontend
├── .env.example              环境变量模板
├── README.md                 启动说明
└── AGENTS.md                 项目开发约定
```

## 一键启动

在项目根目录运行：

```bash
cp .env.example .env
docker compose up --build
```

- Web 看板：<http://localhost:3000>
- API 健康检查：<http://localhost:8000/healthz>
- API 文档：<http://localhost:8000/docs>

完成后可运行 `python3 scripts/demo.py` 查看终端闭环演示。首次本地执行需要安装后端依赖，具体见[演示指南](DEMO.md)。

## 页面入口

| 页面 | 内容 |
| --- | --- |
| `/dashboard` | 试点概览、Skill 状态、指标趋势和 OKR |
| `/workflows` | 工作流列表与节点状态 |
| `/brief` | 上传或粘贴已有 Brief，AI 提取后可编辑并由人工确认 |
| `/workflows/[id]/review` | 人工审核工作流输出并提交结论 |
| `/skills` | Skill 可用状态和评测摘要 |
| `/badcases` | Badcase 列表 |
| `/creators` | 达人列表和分层 |
| `/settings` | 账户、工作区成员、订阅和 API Key 管理 |
| `/invite` | 接受工作区邀请并设置登录密码 |

## 当前演示数据说明

平台集成使用 mock/fixture；界面在 API 不可用时会回退到 mock，并显示数据来源。素材记忆和实时 LLM 生成需要相应配置。达人资料表当前没有演示播种数据时，达人列表会为空。演示中的百分比指标是话术口径，不代表本地 fixture 验证出的投放成效。

## 客户 API Key

后端通过 `TENANT_API_KEYS` 环境变量配置租户 ID 到 API Key 的映射。每个客户在工作台右上角录入自己的 Key；后端从 Key 解析租户，拒绝跨租户查询和工作流访问。Key 在浏览器本地保存，请通过安全渠道单独分发；不要提交进仓库或发送到公开聊天。
