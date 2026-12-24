# 最终需求追踪矩阵

## 核对范围说明

项目中未包含课程原始的「需求分析 / 概要设计 / 详细设计」文档（仅有报告素材 `docs/report_materials/`、
各阶段技术文档与 README）。因此本矩阵不虚构原始需求编号，而是：

1. 以 `docs/report_materials/01_project_overview/project_overview.md` 记录的模块划分 **M1–M10** 作为需求来源；
2. 结合 Phase 05 任务书明确列出的验收范围（认证权限、课程章节、选课学习、统计、推荐、预测、学习计划、作业、成绩、管理员）；
3. 逐条对照真实后端路由、前端页面与验证证据。

**未核对项**：原始需求文档中可能存在的个别条目（如在线考试是否为必交付项）无法取得原文，
本矩阵不对其下结论。在线考试本阶段未开发。

## 追踪矩阵

| 编号 | 需求名称 | 后端模块 | 前端页面 | 实现状态 | 验证证据 | 影响验收 |
| --- | --- | --- | --- | --- | --- | --- |
| M1 | 用户认证与权限管理 | `routers/auth.py`、`core/dependencies.py`、`admin_service` | LoginView、路由守卫、401 拦截 | 已实现 | 浏览器 23 项；闭环 F1–F5；`test_auth_and_schema.py` | 是 |
| M2 | 课程与章节管理 | `routers/teacher.py`、`courses.py`、`teacher_service`、`course_service` | CourseCenter/Detail、TeacherCourses、ChapterEditor | 已实现 | 闭环 A1；`test_dashboards_and_courses.py`、`test_phase02_business.py` | 是 |
| M3 | 智能课程推荐（NeuML） | `recommendation_service`、`ml/inference/recommender.py` | RecommendationView | 已实现 | 真实 NeuMF 推理（`strategy=neumf`）；降级 cold_start/unknown_user；闭环 C | 是 |
| M4 | 学习过程与进度 | `learning_service`、`progress_service` | LearningView、MyCourses | 已实现 | 闭环 A3–A6（计时/幂等/进度/学情） | 是 |
| M5 | 学习成绩预测（MLP） | `prediction_service`、`ml/inference/predictor.py` | ScorePredictionView | 已实现 | 真实 MLP 推理；`insufficient_data`/`official_grade_published`；闭环 D、E4 | 是 |
| M6 | 正式成绩管理 | `grade_service` | TeacherGradesView、GradesView | 已实现 | 闭环 E1–E3（后端 Decimal 计算 89.8） | 是 |
| M7 | 作业发布与提交批改 | `assignment_service`、`submission_service` | TeacherAssignments、AssignmentGrading、AssignmentsView | 已实现 | 闭环 B1–B5 | 是 |
| M8 | 学习计划与统计分析 | `study_plan_service`、`analytics_service` | AnalyticsView、StudyPlanView、TeacherStudents | 已实现 | 闭环 D3；浏览器 analytics/plan 页面 | 是 |
| M9 | 管理后台 | `routers/admin.py`、`admin_service` | AdminDashboard/Users/Courses/Categories/SystemStatus | 已实现 | 浏览器 admin 5 页；闭环 F4 | 是 |
| M10 | 深度学习服务（在线推理） | `model_runtime`、`ml/inference/model_manager.py` | SystemStatusView（展示 `/health`） | 已实现 | 两模型 loaded；CPU 推理；SHA256 一致 | 是 |
| — | 在线考试 | 无 | 无 | 未实现 | 原始需求不可得，本阶段未开发 | 否（待原文确认） |

## 结论

M1–M10 全部实现并有真实验证证据。唯一未实现的是在线考试，其是否为必交付项因原始需求文档不可得而无法判定，
已在最终验收材料中如实标注。
