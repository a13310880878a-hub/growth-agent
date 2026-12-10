# Growth Agent 端到端演示

## 快速开始

优先使用本机 Python 运行。首次运行前，在仓库根目录安装后端依赖：

```bash
python3 -m pip install -e backend
```

然后运行演示：

```bash
python3 scripts/demo.py
```

如果本机 pip 因证书或网络问题无法安装依赖，且 Docker Compose 镜像已构建，可直接使用容器内依赖运行（无需访问 PyPI）：

```bash
docker compose run --rm --no-deps \
  -v "$PWD/scripts:/demo/scripts:ro" \
  -v "$PWD/demo_runs:/demo/demo_runs" \
  --entrypoint python backend /demo/scripts/demo.py
```

每次运行后会更新 `demo_runs/latest.md`（逐步产物，适合直接阅读）和 `demo_runs/latest.json`（完整结构化结果）。

默认输入是一个日语卖点（“轻巧易携带”）、日本市场、日语和 TikTok。内置素材 mock 提供日语、中文和英语样例；其他语种会以英语样例内容演示，但仍会将指定语种传入排期 brief。可用参数换成试点客户的 brief：

```bash
python3 scripts/demo.py --selling-point "轻巧易携带" --market Japan --language Japanese --platform tiktok
```

脚本使用仓库已有的 LangGraph 工作流、素材生成 Skill、A/B 排期 Skill、归因规则和周报模板。它用内置结构化响应模拟 LLM，不需要 API Key、Docker、PostgreSQL、Redis 或网络连接。所有数据库写入和向量记忆写入都在本演示中关闭。

达人审核和结算 Skill 当前尚未在仓库实现，因此脚本用明确标注的 mock 输出演示节点位置和结果形状。指标数据、预算申请和两次人工决策也是演示 fixture；脚本会自动 resume 两个 HITL 节点，不会连接真实平台或改变真实广告预算。

## 演示流程

| 步骤 | 现场展示 | 预期产出 |
| --- | --- | --- |
| 1 | 输入一个卖点、目标市场、语种和投放平台 | 结构化 brief |
| 2 | 素材生成 | 3 个脚本、文案和分镜变体 |
| 3 | HITL 素材审核 | 自动模拟采纳前 2 个变体、驳回第 3 个 |
| 4 | A/B 测试排期 | 2 个测试组、每日预算和停止条件 |
| 5 | 指标回收与归因 | 4 天模拟数据，触发素材衰退、CPI 异常和预算错配规则 |
| 6 | HITL 预算调整 | 自动模拟审核下一周期预算申请 |
| 7 | 达人审核和结算 | 展示评分卡、结论、金额和异常清单（mock Skill） |
| 8 | 周报和评测 | Markdown 周报、六维单样本演示得分及 P0 门槛结果 |

演示素材、指标和 HITL 决策是确定性的，方便重复讲解。P0 结果会按单次模拟素材审核的 2/3 采纳率计算，因此人工采纳维度可能未达 80% 门槛；这不是正式评测结论。正式六维评测请使用 `backend/app/eval/runner.py` 和对应评测集。

## 演示话术

1. “我们给系统一个卖点和日本市场、日语目标，它一次生成三个可以进入审核的素材版本；每个版本都带脚本、广告文案和分镜结构。”
2. “系统不会直接把素材推向投放。这里经过人工审核，我采纳两个、退回一个，后续测试只针对采纳的版本排期。”
3. “排期 Skill 把预算拆成测试组和每日计划，并把 CPI、CVR、ROI、样本量等停止条件一起给出。”
4. “现在注入一组可重复的模拟表现数据。归因规则识别素材 ROI 连续走低、CPI 超过目标和预算消耗错配，并给出操作建议。”
5. “预算变化会再次暂停，等人确认后才继续；之后演示达人审核评分卡、合作结算清单和一页周报。”
6. “屏幕上的六维分数用于展示评测接口如何呈现。单条样本的结果不能代表线上效果，正式门槛要看评测集运行结果。”

## 简历指标的讲解口径

| 简历指标 | 建议讲法 |
| --- | --- |
| 素材效率 +70% | “目标/项目口径：相对人工基线提升 70%。本次 demo 展示从单个 brief 批量生成三个候选素材的流程；该脚本不计算或验证这个提升值。” |
| 测试周期 -50% | “目标/项目口径：测试周期缩短 50%。demo 展示自动分组、预算拆分和日程生成；该脚本没有对照组周期数据。” |
| CPI -12% | “目标/项目口径：CPI 降低 12%。demo 用模拟指标展示 CPI 异常识别，不代表真实投放结果。” |
| ROI +15% | “目标/项目口径：ROI 提升 15%。demo 展示归因规则如何追踪素材表现和触发复测，不将 fixture 数值当成实绩。” |

上述百分比是演示讲稿中的项目/简历指标口径，不由本地 fixture、单次运行或这段脚本独立验证。对外讲解时应以项目实际测量口径、时间范围和基线数据为依据。

## 故障提示

- “演示依赖尚未安装”：从仓库根目录运行 `python3 -m pip install -e backend`，然后重试演示命令。
- 素材结构校验失败或 Skill 抛错：检查 `backend/app/skills/material_generate/prompts/v1.md` 与输出模型定义。
- 工作流没有到达 HITL 中断：检查 `backend/app/orchestrator/graph.py` 的节点边和 `backend/app/orchestrator/hitl.py` 的中断动作。
- 归因规则无法读取：检查 `backend/app/skills/attribution/rules.yaml` 是否存在且为有效 YAML。
