# Phase 04 验收矩阵

| 需求 | 验收证据 | 结果 |
| --- | --- | --- |
| 学生登录/三角色路由/权限守卫 | 浏览器验证 23 项 0 失败；学生访问教师页跳转 403（`24_role_guard.png`） | PASS |
| 学生首页真实统计 | `/student/dashboard` 数据展示（`02_student_home.png`） | PASS |
| 课程中心搜索/筛选/分页 | `GET /courses` + 分类/难度/排序 | PASS |
| 课程详情/选课/退课 | `POST /courses/{id}/enroll`、`DELETE .../enrollment` | PASS |
| 在线学习/计时/完成/恢复 | 浏览器实测计时器运行并写入 6 秒真实学习事件；事件幂等与重叠校验沿用后端 | PASS |
| 智能推荐 NeuMF | 演示学生 `strategy=neumf, degraded=false`；新用户如实降级为 `unknown_user` | PASS |
| 成绩预测 MLP | 六维特征 + 四类概率 + 建议；正式成绩发布后返回 `official_grade_published` | PASS |
| 学习分析/学习计划 | `GET /student/analytics`、`GET /student/study-plan`（ECharts 趋势 + 计划列表） | PASS |
| 学生作业/成绩 | 作业列表、提交、重交限制、批改结果、正式成绩 | PASS |
| 教师工作台 | `/teacher/dashboard`（`11_teacher_dashboard.png`） | PASS |
| 课程/章节管理 | 增删改、排序、Markdown 预览、发布/归档 | PASS |
| 学生学情 | `/teacher/courses/{id}/students` + `/analytics` | PASS |
| 教师作业管理与批改 | 创建/发布/关闭/统计/批改 | PASS |
| 教师成绩管理 | 录入草稿、后端计算总评、发布 | PASS |
| 管理员用户/课程/分类 | 全量 CRUD 页面 | PASS |
| 系统状态真实模型状态 | `/health` 显示 NeuMF/MLP 已加载（`19_system_status.png`） | PASS |
| 六条业务闭环 | `scripts/verify_phase04_closures.py`：26 项全部通过 | PASS |
| 后端回归 | pytest 192 passed | PASS |
| ML 回归 | pytest 55 passed | PASS |
| TypeScript 检查 | `vue-tsc --noEmit` 通过 | PASS |
| 生产构建 | `vite build` 通过 | PASS |
| 模型权重完整性 | 前后 SHA256 完全一致 | PASS |
