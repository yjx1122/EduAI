# Phase 04A 前端现状审计

## 1. 审计结论

**状态：B（只存在部分前端源码）**

`frontend/src/` 在云端上传后仅保留了 Phase 03A 的 AI 最小页面骨架：

| 文件 | 说明 |
| --- | --- |
| `src/main.ts` | 应用入口（Pinia + Router + Element Plus） |
| `src/App.vue` | 仅 `<router-view>` |
| `src/api/http.ts` | Axios 封装 + 推荐/预测/我的课程/登录 4 个接口 |
| `src/stores/auth.ts` | 极简登录状态（localStorage） |
| `src/router/index.ts` | 仅登录、推荐、成绩预测 3 条路由 |
| `src/views/auth/LoginView.vue` | 简易登录页 |
| `src/views/student/RecommendationView.vue` | 智能推荐页 |
| `src/views/student/ScorePredictionView.vue` | 成绩预测页 |
| `src/styles/theme.css`、`components.css` | 基础设计变量 |

Phase 01/02 已实现的共享布局、学生首页、课程中心、课程详情、我的课程、在线学习、
教师课程管理、章节编辑器、学情、管理员用户/课程管理等页面源码均缺失。

## 2. 可恢复来源排查

| 来源 | 结果 |
| --- | --- |
| `frontend/dist/` | 只有最近一次构建的 3 个 AI 页面的哈希产物，无法还原源码 |
| `EduAI_Report_Materials.zip` | 仅含 `frontend/src/api/http.ts` 一个前端文件 |
| `docs/report_materials/02_source_code/frontend` | 仅含 `src/api/` 空目录 |
| 项目内 Git 历史 | 项目目录不是 git 仓库，无历史可恢复 |
| 其他备份 | `data/backups/` 只有数据库备份，无前端备份 |

结论：无法从项目内部恢复完整前端，按任务要求不阻塞，基于现有骨架补齐。

## 3. 保留的技术栈

Vue 3 + TypeScript + Vite 6 + Element Plus + Pinia + Vue Router + ECharts，
依赖全部已在 `frontend/node_modules` 中（package-lock.json 未变）。

## 4. 后端接口清单（由 FastAPI app 实际路由生成）

共 53 条路径，全部前缀 `/api/v1`：

| 模块 | 接口 |
| --- | --- |
| 系统 | `GET /health` |
| 认证 | `POST /auth/login`、`GET /auth/me` |
| 学生 | `GET /student/dashboard`、`GET /student/courses`、`GET /student/grades`、`GET /student/study-plan`、`GET /student/analytics`、`GET /student/submissions`、`GET /student/courses/{id}/assignments`、`POST /student/assignments/{id}/submissions`、`GET /student/assignments/{id}/submission` |
| 教师 | `GET /teacher/dashboard`、课程 CRUD/发布/归档、章节 CRUD/排序、`GET /teacher/courses/{id}/students`、`GET /teacher/courses/{id}/analytics` |
| 作业 | 教师作业 CRUD/发布/关闭/统计/提交列表；`POST /teacher/submissions/{id}/grade` |
| 成绩 | `GET /teacher/courses/{id}/grades`、`/grades/statistics`、`PUT /teacher/grades`、`POST /teacher/grades/publish` |
| 管理员 | `GET /admin/dashboard`、用户列表/创建/编辑/启停/重置密码、课程列表/归档/发布、分类 CRUD |
| 课程 | `GET /categories`、`GET /courses`、`GET /courses/{id}`、`POST /courses/{id}/enroll`、`DELETE /courses/{id}/enrollment` |
| 学习 | `GET /learning/courses/{cid}/chapters/{chid}`、`POST /learning/chapters/{id}/complete`、`POST /learning/events` |
| AI | `GET /recommendations`、`GET /predictions/score` |

前端只调用以上真实接口，不新增虚构 API。

## 5. 前端页面与接口对应关系

| 页面 | 使用接口 |
| --- | --- |
| 登录 | `POST /auth/login`、`GET /auth/me` |
| 学生首页 | `GET /student/dashboard` |
| 课程中心 | `GET /courses`、`GET /categories` |
| 课程详情 | `GET /courses/{id}`、`POST /courses/{id}/enroll`、`DELETE /courses/{id}/enrollment` |
| 我的课程 | `GET /student/courses` |
| 在线学习 | `GET /learning/courses/{cid}/chapters/{chid}`、`POST /learning/events`、`POST /learning/chapters/{id}/complete` |
| 智能推荐 | `GET /recommendations`、`POST /courses/{id}/enroll` |
| 成绩预测 | `GET /predictions/score`、`GET /student/courses`、`GET /student/grades` |
| 学习分析/计划 | `GET /student/analytics`、`GET /student/study-plan` |
| 学生作业 | `GET /student/courses/{id}/assignments`、`POST /student/assignments/{id}/submissions`、`GET /student/assignments/{id}/submission`、`GET /student/submissions` |
| 学生成绩 | `GET /student/grades` |
| 教师工作台 | `GET /teacher/dashboard` |
| 教师课程/章节 | `/teacher/courses*`、`/teacher/chapters*`、`GET /categories` |
| 学生学情 | `GET /teacher/courses/{id}/students`、`GET /teacher/courses/{id}/analytics` |
| 教师作业 | `/teacher/assignments*`、`GET /teacher/assignments/{id}/submissions`、`POST /teacher/submissions/{id}/grade` |
| 教师成绩 | `GET /teacher/courses/{id}/grades`、`PUT /teacher/grades`、`POST /teacher/grades/publish` |
| 管理员 | `/admin/*`、`GET /health` |

## 6. 其他审计发现

- `frontend/public/assets/` 下的课程封面、头像、插画目录全部为空，需重新生成同路径的本地 SVG 资源
  （数据库中的 `cover`/`avatar` 字段引用了这些路径）。
- 系统 Node 为 v16，低于 Vite 6 要求的 >=18；项目依赖已安装在 `node_modules`，
  构建时使用环境中随编辑器附带的 Node 22 二进制（不修改系统 Node）。
- `frontend/src/layouts`、`components`、`composables`、`types`、`utils` 目录已为空目录。
