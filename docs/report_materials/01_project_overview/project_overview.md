# EduAI 在线教育管理系统：项目概况

> 素材来源：`/opt/data/private/软件工程大作业` 实际源码（Phase 03C 完成后冻结状态）。
> 本文所有描述均可对照 `project_structure.txt` 与 `02_source_code/` 中的真实文件复核。

## 1. 项目定位

EduAI 是一个"基于深度学习的在线教育管理系统"。业务侧是完整的课程/选课/学习/作业/成绩/学习计划流程，
算法侧是两条真实的深度学习能力：

| 能力 | 模型 | 任务类型 | 在线入口 |
| --- | --- | --- | --- |
| 个性化课程推荐 | NeuMF（GMF + MLP 双塔） | 排序（Top-K） | `GET /api/v1/recommendations` |
| 学习成绩等级预测 | ScoreMLP（6→64→32→4） | 四分类 | `GET /api/v1/predictions/score` |

## 2. 系统功能模块

| 模块编号 | 模块 | 主要使用者 | 代表实现 |
| --- | --- | --- | --- |
| M1 | 认证与权限（JWT + 角色） | 全部 | `backend/app/core/security.py`、`dependencies.py` |
| M2 | 课程与章节管理 | 教师 / 管理员 | `backend/app/routers/courses.py`、`teacher.py` |
| M3 | 智能课程推荐 | 学生 | `services/recommendation_service.py` |
| M4 | 学习过程与进度 | 学生 | `services/learning_service.py`、`progress_service.py` |
| M5 | 学习成绩预测 | 学生 | `services/prediction_service.py` |
| M6 | 正式成绩管理 | 教师 / 学生 | `services/grade_service.py` |
| M7 | 作业发布与提交批改 | 教师 / 学生 | `services/assignment_service.py`、`submission_service.py` |
| M8 | 学习计划与统计分析 | 学生 / 教师 | `services/study_plan_service.py`、`analytics_service.py` |
| M9 | 管理后台 | 管理员 | `services/admin_service.py` |
| M10 | 深度学习服务 | 后端进程内 | `ml/inference/model_manager.py` 等 |

## 3. 技术栈及实际版本

版本来自 `backend/requirements.txt`、`frontend/package.json` 与本次实际运行环境（`.venv_linux`）。

| 层次 | 技术 | 版本 | 证据 |
| --- | --- | --- | --- |
| 后端语言 | Python | 3.10.12 | `python -V` 实测 |
| Web 框架 | FastAPI | 0.115.6 | `requirements.txt` / 实测 import |
| ASGI 服务器 | uvicorn | 0.33.0 | `requirements.txt` |
| ORM | SQLAlchemy | 2.0.36 | `requirements.txt`（2.0 声明式 `Mapped` 风格） |
| 数据校验 | pydantic | 2.10.4 | `requirements.txt` |
| 配置 | pydantic-settings | 2.7.1 | `requirements.txt` |
| 认证 | PyJWT | 2.9.0 | `requirements.txt` |
| 密码哈希 | argon2-cffi | 23.1.0 | `requirements.txt` |
| 数据库 | SQLite（开发/演示） | Python 内置 sqlite3 | `app/core/config.py` 的 `DATABASE_URL` |
| 测试 | pytest | 8.3.4 | `requirements.txt` / 实测 |
| 深度学习 | PyTorch | 2.3.0 | 实测（GPU 训练、CPU 推理） |
| 数值计算 | NumPy | 1.26.4 | 实测 |
| 机器学习基线 | scikit-learn | 1.7.2 | 实测（逻辑回归/随机森林对照） |
| 前端框架 | Vue | ^3.5.13 | `frontend/package.json` |
| 前端语言 | TypeScript | ~5.7.2 | `frontend/package.json` |
| 前端构建 | Vite | ^6.0.7 | `frontend/package.json` |
| 状态管理 | Pinia | ^2.3.0 | `frontend/package.json` |
| 路由 | vue-router | ^4.5.0 | `frontend/package.json` |
| UI 组件 | Element Plus | ^2.9.1 | `frontend/package.json` |
| 图表 | ECharts | ^5.5.1 | `frontend/package.json` |
| HTTP 客户端 | axios | ^1.7.9 | `frontend/package.json` |

## 4. 后端分层架构

后端是严格的四层结构，依赖方向单向向下：

```
Router（路由层）      app/routers/*.py     参数校验、依赖注入、统一响应包装
        ↓
Service（业务层）     app/services/*.py    业务规则、事务、权限归属校验
        ↓
Model（数据层）       app/models/*.py      SQLAlchemy 2.0 ORM 实体与约束
        ↓
Database              app/core/database.py  Engine / SessionLocal / get_db
```

横切能力：

- `app/core/config.py`：集中配置（路径、数据库、JWT、CORS）。
- `app/core/security.py`：密码哈希与 JWT 签发/解析。
- `app/core/dependencies.py`：`get_current_user`、`require_roles` 及 `require_student/teacher/admin`。
- `app/core/exceptions.py`：`AppError` 业务异常与全局异常处理器。
- `app/schemas/*.py`：pydantic 请求/响应模型。
- `app/utils/labels.py`：状态码到中文标签的映射。

## 5. 各层调用关系（真实调用链示例）

以"学生提交作业"为例：

```
POST /api/v1/student/assignments/{id}/submissions      routers/assignments.py::submit
  → Depends(require_student)                          core/dependencies.py  （JWT → User，角色校验）
  → Depends(get_db)                                   core/database.py      （Session 生命周期）
  → SubmissionCreateRequest                           schemas/assignment.py （content 1..5000 字符）
  → submission_service.submit_assignment(db, user, assignment_id, content)
      → _published_assignment()  → app/models/assessment.py::Assignment
      → _enrollment()            → app/models/course.py::Enrollment
      → validate_content()
      → _is_late()
      → db.query(Submission) ... db.commit()           （UNIQUE 约束 + IntegrityError 回退）
  → ApiResponse(data=...)                             schemas/common.py
```

成绩预测的调用链跨到 ML 层：

```
GET /api/v1/predictions/score?course_id=..            routers/predictions.py::score_prediction
  → prediction_service.predict_course_score()        backend 业务校验（课程/选课/正式成绩/数据量）
      → ml.data.feature_engineering.six_dim_features  与训练完全相同的特征函数
      → ml.inference.predictor.predict_level           transform(scaler) → MLP 前向 → softmax
      → ml.inference.predictor.generate_learning_advice 四项条件 → 学习建议
```

## 6. 数据库核心表及其关系

实体定义见 `backend/app/models/user.py`、`course.py`、`learning.py`、`assessment.py`。

```
users 1 ──< courses (teacher_id)          courses 1 ──< chapters
users 1 ──< enrollments >── 1 courses     courses 1 ──< enrollments
users 1 ──< learning_progress >── 1 chapters
users 1 ──< learning_logs >── 1 courses (chapter_id 可空)
courses 1 ──< assignments 1 ──< submissions >── 1 users
users 1 ──< grades >── 1 courses          categories 1 ──< courses
```

| 表 | 主键/唯一约束 | 关键外键 | 说明 |
| --- | --- | --- | --- |
| `users` | `username` UNIQUE | — | `role ∈ {student,teacher,admin}`，`token_version` 使旧 JWT 失效 |
| `categories` | `name` UNIQUE | — | 课程分类（NeuMF 的类别特征来源） |
| `courses` | — | `category_id`, `teacher_id` | `status ∈ {draft,published,archived}` |
| `chapters` | `(course_id, sort_order)` UNIQUE | `course_id` | 章节内容与预计时长 |
| `enrollments` | `(student_id, course_id)` UNIQUE | `student_id`, `course_id` | `status ∈ {active,completed,dropped}` |
| `learning_progress` | `(student_id, chapter_id)` UNIQUE | `student_id`, `chapter_id` | 进度百分比、是否完成 |
| `learning_logs` | `event_id` UNIQUE | `student_id`, `course_id`, `chapter_id` | 有效学习时长与去重事件 |
| `assignments` | — | `course_id` | `status ∈ {draft,published,closed}` |
| `submissions` | `(assignment_id, student_id)` UNIQUE | `assignment_id`, `student_id` | `status ∈ {submitted,late,graded}` |
| `grades` | `(student_id, course_id)` UNIQUE | `student_id`, `course_id` | 正式成绩，`published_at` 非空即已公布 |

## 7. 深度学习模型的训练与在线推理流程

### 7.1 训练（离线）

1. 数据生成：`ml/data/generate_demo_data.py`（V1，NeuMF 用）与 `generate_education_v2.py`（V2，成绩预测用）。
2. 数据准备：`ml/data/prepare_dataset.py` / `prepare_dataset_v2.py` 按时间截点构造样本。
3. 特征工程：`ml/data/feature_engineering.py`（六维特征、历史行为特征、标准化参数只在训练集拟合）。
4. 训练：`ml/training/train_mlp.py`、`train_ncf.py`、`experiments_mlp_v2.py`。
5. 评估与落盘：`ml/training/evaluate.py`、`deploy_phase03c.py` → `ml/artifacts/`。

### 7.2 在线推理

1. 应用启动时 `ModelManager.load_all()` 只加载一次，绝不训练（`ml/inference/model_manager.py`）。
2. 每个模型独立成槽位 `_ModelSlot`，任一加载失败不影响另一个。
3. 加载后执行真实冒烟前向，并校验 ID 映射/标准化参数维度与模型一致；不凭文件存在就宣称已加载。
4. 请求到来时由 backend service 查库构造输入，调用 `ml/inference/*` 做前向，返回概率或分数。
5. 任何异常都降级为明确原因（`model_unavailable` / `infer_error` / `cold_start` 等），不返回随机结果。

## 8. 数据来源声明

本项目当前所有训练数据均为**模拟数据**（`SYNTHETIC_EDUCATIONAL_DATA` / `SYNTHETIC_EDUCATIONAL_DATA_V2`），
不是真实教学数据。业务数据库只用于输入分布检查与运行质量检查，不代表真实教学场景准确率。
