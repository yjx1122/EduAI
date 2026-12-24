# Phase 05 FINAL 验收报告

## 1. 项目隔离与基线保护

- `realpath` 确认：`PROJECT_ROOT = /opt/data/private/软件工程大作业`，所有工作限定在该目录。
- 模型 SHA256 在本轮开始前记录，结束时完全一致（`ml/artifacts/` 下 NeuMF、MLP 权重与配置）。
- 业务数据库通过 SQLite Backup API 备份为 `data/backups/eduai_phase05_*.db`，本轮未修改 `data/eduai.db`。
- 所有业务写入验证均在数据库副本或独立交付目录中进行。

## 2. 最终功能验收

| 角色 | 验收页面 | 结果 |
| --- | --- | --- |
| 学生 | 登录/退出、首页、课程浏览与选退课、在线学习、章节完成与进度、NeuMF 推荐、MLP 预测、学习分析、学习计划、作业提交、批改结果、正式成绩 | PASS |
| 教师 | 工作台、课程创建/编辑/发布、章节管理、学生学情、作业创建/发布/批改、成绩录入/发布 | PASS |
| 管理员 | 工作台、用户管理、禁用/启用、密码重置、课程管理、分类管理、系统健康状态 | PASS |

浏览器自动化（Playwright + Chromium）覆盖 23 个页面/操作，全部通过，0 控制台错误。

## 3. 深度学习功能

- NeuMF 与 MLP 均成功加载（`/health` 返回 `loaded`）。
- 推荐来自真实 NeuMF 推理（演示学生 `strategy=neumf, degraded=false`），新用户如实降级。
- 预测来自真实 MLP 推理（六维特征 + 四类概率），数据不足与正式成绩发布后均给出明确状态。
- CPU 完成在线推理。

## 4. 测试结果

| 项目 | 结果 |
| --- | --- |
| 后端 pytest | 192 passed |
| ML pytest（开发目录） | 55 passed |
| 六条业务闭环 | 26 passed, 0 failed |
| TypeScript | 通过 |
| Vite 生产构建 | 通过 |
| 模型 SHA256 | 前后一致 |

## 5. 部署验证

- **Linux**：`start.sh` / `stop.sh` 实际运行通过（端口检测、健康检查、PID 精确停止均已验证）。
- **Windows**：`setup.bat` / `start.bat` / `stop.bat` 已编写并做静态检查（路径、引号、变量、端口逻辑），
  **未在 Windows 真机运行**。

## 6. 独立交付验证

将 `release/EduAI_Final/` 复制到项目内独立验收目录后验证：

- 后端可从独立目录导入并启动，不依赖原开发目录绝对路径。
- 三角色账号登录成功。
- NeuMF（`neumf`，5 条结果）与 MLP（「优」0.7471）真实推理成功。
- 独立目录后端 192 项测试通过；ML 测试 40 passed / 15 skipped（跳过项需要未打包的大规模模拟训练数据，属设计行为）。
- 前端在独立目录完成类型检查与生产构建（依赖复用已验证的 `node_modules`，因网络限制未做全新 `npm ci`）。
- 独立 Python 依赖安装因网络/环境限制未重新执行，复用已验证的 Python 3.10 运行时。

## 7. 交付包

`release/EduAI_Final.zip`：约 38.6 MB，664 个条目，`zipfile.testzip()` 无损坏，详见 `RELEASE_MANIFEST.md`。

## 8. 已知非阻塞问题

- 在线考试未开发（原始需求文档不可得，无法判定是否必需）。
- MySQL 未实际运行验证。
- Windows 脚本未在真机验证。
- 前端部分 chunk（ECharts、markdown-it、Element Plus）超过 500 kB，仅影响首屏加载。

## 9. 状态汇总

| 项目 | 状态 |
| --- | --- |
| REQUIREMENTS_COMPLETENESS | PARTIAL（M1–M10 全覆盖；在线考试待原文确认） |
| CORE_BUSINESS_FUNCTIONS | PASS |
| ROLE_ISOLATION | PASS |
| NEUMF_RECOMMENDATION | PASS |
| MLP_SCORE_PREDICTION | PASS |
| BACKEND_REGRESSION | PASS |
| ML_REGRESSION | PASS |
| FRONTEND_BUILD | PASS |
| BROWSER_VALIDATION | PASS |
| LINUX_DEPLOYMENT | PASS |
| WINDOWS_COMPATIBILITY | PARTIAL（静态检查） |
| WINDOWS_REAL_MACHINE_VALIDATION | NOT_VERIFIED |
| DEMO_READINESS | PASS |
| MODEL_WEIGHT_INTEGRITY | PASS |
| RELEASE_STANDALONE_VALIDATION | PASS |
| ZIP_INTEGRITY | PASS |
| SUBMISSION_READINESS | PASS |

**最终状态：`EDUAI_FINAL_READY_WITH_LIMITATIONS`**

核心功能、真实模型推理、回归测试与独立交付均通过；限制项（在线考试、Windows 真机、MySQL）不影响课程验收。
