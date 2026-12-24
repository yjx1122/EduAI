# EduAI 智能在线教育平台

《基于深度学习的在线教育管理系统》课程大作业 · 最终交付版本。

EduAI 是一个面向学生、教师、管理员三种角色的在线教育平台。业务侧覆盖课程/章节、选课与在线学习、学习记录与统计、作业发布/提交/批改、正式成绩管理、管理员后台；算法侧接入两个真实深度学习模型：**NeuMF 个性化课程推荐** 与 **MLP 学习成绩预测**。所有页面均调用真实后端接口，不使用前端模拟数据。

## Windows 便携版与源码基线

从 [2026-12-24 基线发行版](https://github.com/yjx1122/EduAI/releases/tag/baseline-20261224) 下载 `EduAI_Windows_Portable.zip`，完整解压到可写目录，按包内说明运行 `EduAI.exe`。GitHub 自动生成的 Source code 压缩包只包含仓库文件。

源码运行请按下文安装依赖。Git 不跟踪运行数据库和前端构建产物。首次运行 setup 时会初始化演示数据。要使用与便携版完全相同的模拟数据，请在首次安装前将便携包中的 `_internal/data/eduai.db` 复制到源码根目录的 `data/eduai.db`，已有数据库请先备份。演示账号仅供本地使用。

## 核心功能

| 模块 | 说明 |
| --- | --- |
| 认证与权限 | JWT 登录，学生/教师/管理员三角色路由与接口双重隔离，禁用账号与密码重置使旧令牌立即失效 |
| 课程与章节 | 教师创建/编辑/发布/归档课程，章节增删改、排序、Markdown 编辑与预览 |
| 选课与在线学习 | 课程中心搜索筛选、选退课、沉浸式学习页、章节完成、学习计时与幂等上报 |
| 学习分析 | 学习时长趋势、课程完成进度、活跃情况、基础风险提醒（ECharts） |
| 智能推荐 | NeuMF 真实推理，已选课程自动排除，冷启动/未知用户/模型不可用时如实降级为热门推荐 |
| 成绩预测 | MLP 真实推理，输出等级、置信度、四类概率、六维特征与学习建议 |
| 学习计划 | 按未完成章节、预测风险与每日时间预算生成计划（不新增数据表） |
| 作业管理 | 教师创建/发布/关闭作业，学生提交/重交，教师在线批改（分数+评语） |
| 正式成绩 | 平时 40% + 期末 60%，后端 Decimal 计算总评与等级，草稿→发布 |
| 管理员后台 | 用户管理、课程发布/归档、分类管理、系统健康状态 |

## 技术栈

| 层 | 技术 |
| --- | --- |
| 前端 | Vue 3 + TypeScript + Vite 6、Element Plus、Pinia、Vue Router、Axios、ECharts、Lucide 图标、markdown-it |
| 后端 | Python 3.10 + FastAPI、Uvicorn、SQLAlchemy 2.x、Pydantic 2.x、PyJWT、Argon2 |
| 深度学习 | PyTorch（训练可用 GPU，在线推理固定 CPU）、NumPy |
| 数据库 | SQLite（默认，已启用外键）/ 可通过 `DATABASE_URL` 切换 MySQL |
| 测试 | Pytest + FastAPI TestClient、vue-tsc 类型检查、Vite 生产构建、Playwright 浏览器验证 |

## 系统总体架构

```
┌────────────────────── 浏览器 (Vue 3 SPA) ──────────────────────┐
│  views/ (学生/教师/管理员)  ←→  stores/auth (Pinia)             │
│         │  api/*.ts (axios, /api/v1)                            │
└─────────┼──────────────────────────────────────────────────────┘
          │ HTTP + JWT
┌─────────▼───────────────── FastAPI 后端 ───────────────────────┐
│ routers/  →  services/  →  models/ (SQLAlchemy) → SQLite/MySQL  │
│                  │                                              │
│                  ├→ ml/inference/ (ModelManager, CPU 推理)      │
│                  │      ├ NeuMF  → 课程推荐                    │
│                  │      └ ScoreMLP → 成绩预测                  │
└─────────────────────────────────────────────────────────────────┘
```

后端严格分层：Router（参数校验/依赖注入）→ Service（业务规则/事务/权限归属）→ Model（ORM 约束）→ Database。

## NeuMF 推荐原理

NeuMF（Neural Matrix Factorization）融合两条分支：

- **GMF**：用户/课程嵌入逐元素相乘，捕捉线性交互。
- **MLP**：用户/课程嵌入拼接后经多层全连接（128→64→32），捕捉非线性交互。
- 另加最近 50 条学习行为的辅助特征，用 `BCEWithLogitsLoss` 训练。

在线流程：JWT 学生 → 最近 50 条学习行为 → 已选课程 → 已发布候选课程 → 个性化条件检查 → NeuMF 打分 → 过滤已选/草稿/归档 → 排序取 Top-K。评估使用完整候选集，Recall@10 / NDCG@10 均超过 Popularity 基线。

## MLP 成绩预测原理

- 输入 6 维特征：累计有效学习分钟、近 7 天分钟、章节完成率、近 14 天活跃天数、作业提交率、已批改作业均分。
- 结构：6 → 64 → 32 → 4（差/中/良/优），标准化参数只在训练集拟合。
- 课程周期 60% 处为时间截点，截点后的数据绝不作为输入。
- 数据不足（有效行为 < 10 条或章节完成率为 0）、正式成绩已发布、模型不可用、推理异常分别返回明确原因，绝不给随机等级。

## 项目目录结构

```
├── backend/               FastAPI 后端（app/ 分层 + tests/）
├── frontend/              Vue 3 前端（src/ 源码 + public/assets 本地资源）
├── ml/                    深度学习模块（models/ training/ inference/ artifacts/）
├── data/                  SQLite 数据库与备份（运行时）
├── docs/                  技术文档、测试证据、截图
├── scripts/               演示数据、数据库备份、验收脚本
├── release/               本地打包输出（不纳入 Git）
├── setup.sh / start.sh / stop.sh      Linux/macOS
├── setup.bat / start.bat / stop.bat   Windows
└── .env.example
```

## 安装与启动

> 演示数据为项目构造的模拟数据，不包含真实私人数据或生产凭据。

### Linux / macOS

```bash
./setup.sh     # 创建 .venv_linux 并安装依赖、初始化演示数据
./start.sh     # 启动后端 + 前端
./stop.sh      # 停止
```

### Windows

```bat
setup.bat
start.bat
stop.bat
```

默认地址：

| 地址 | 说明 |
| --- | --- |
| http://127.0.0.1:5173 | 前端页面 |
| http://127.0.0.1:8000/docs | Swagger 接口文档 |
| http://127.0.0.1:8000/api/v1/health | 健康检查 |

环境要求：Python 3.10+、Node.js 18+（推荐 22，Vite 6 需要）。

## 演示账号

| 角色 | 用户名 | 密码 |
| --- | --- | --- |
| 学生 | `student` | `EduAI@123` |
| 教师 | `teacher` | `EduAI@123` |
| 管理员 | `admin` | `EduAI@123` |

> 仅供本地演示。正式部署请务必修改默认密码并设置 `JWT_SECRET`。

## 主要功能操作

1. **学生**：登录 → 首页查看概览 → 课程中心选课 → 我的课程 → 在线学习（自动计时）→ 完成章节 → 智能推荐 / 成绩预测 / 学习分析 / 学习计划 → 作业提交与成绩查询。
2. **教师**：登录 → 工作台 → 课程管理（建课、章节编辑、发布）→ 学情 → 作业管理（发布、批改）→ 成绩管理（录入、发布）。
3. **管理员**：登录 → 工作台 → 用户管理 → 课程管理 → 分类管理 → 系统状态。

## 自动化测试

```bash
# 后端（192 项）
cd backend && ../.venv_linux/bin/python -m pytest -q && cd ..

# 深度学习模块（55 项）
.venv_linux/bin/python -m pytest ml/tests -q

# 前端类型检查与构建
cd frontend && npm run typecheck && npm run build

# 六条核心业务闭环（需后端运行在 8013 以外的端口时调整 --base）
.venv_linux/bin/python scripts/verify_phase04_closures.py --base http://127.0.0.1:8000/api/v1
```

## 关键实验结果

| 模型 | 指标（完整候选集评估） | 基线与对照 |
| --- | --- | --- |
| NeuMF 推荐 | Recall@10 / NDCG@10 超过 Popularity | 见 `ml/results/ncf_metrics.json` |
| MLP 成绩预测 | 宏平均 F1、混淆矩阵、逐类指标 | 见 `docs/phase03c/05_model_evaluation.md` |

所有训练数据为模拟教育数据（`SYNTHETIC_EDUCATIONAL_DATA`），指标代表合成数据上的离线评估，不代表真实教学场景性能。

## 常见问题

- **端口被占用**：先运行 `stop.sh` / `stop.bat`，或设置 `BACKEND_PORT` / `FRONTEND_PORT`。
- **模型状态为 not_found**：确认 `ml/artifacts/` 中存在 `ncf_best.pth`、`mlp_best.pth`、`id_mapping.json`、`scaler.json`、`model_config.json`。
- **登录提示令牌失效**：账号可能被禁用或密码被重置，重新登录即可。
- **没有演示数据**：确认 `data/eduai.db` 存在，或运行 `scripts/seed_data.py`。

## 已知局限

- 训练/评估使用模拟教育数据，指标不能外推到真实教学场景。
- 在线推理仅 CPU；MySQL 尚未实际运行验证。
- Windows 启动脚本仅在 Linux 环境做了静态路径与语法检查，未在 Windows 真机运行。
