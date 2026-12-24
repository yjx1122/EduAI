# Phase 03B 业务模块技术说明

## M7 作业管理

代码：`backend/app/services/assignment_service.py`、`submission_service.py`，
路由 `backend/app/routers/assignments.py`、`submissions.py`，Schema `backend/app/schemas/assignment.py`。

### 作业状态机

```
draft --publish--> published --close--> closed
  |                                  ^
  +--------------close: 409----------+（草稿不能直接关闭）
```

- 重复发布、关闭后重新发布、重复关闭均返回 409。
- 已有关联提交的作业不物理删除，只允许关闭。

### 提交规则（`submit_assignment`）

1. 必须为已选课学生；作业必须已发布、未关闭。
2. 内容 `strip()` 后不得为空；原始长度 ≤ 5000。
3. `now == deadline` 视为准时；`now > deadline` 记为迟交。
4. 未批改的提交可覆盖重交；已批改的提交返回 409。
5. 同一学生同一作业只有一条提交记录（唯一约束兜底）。
6. 并发首次提交：`IntegrityError` 后回滚并更新先插入的记录，
   不会产生重复记录或 500。

### 批改

- 只有课程所属教师（或管理员）可批改；分数必须为 0 ≤ score ≤ total_score 的有限数。
- 使用条件更新 `WHERE status != 'graded'`，并发批改时只有一次成功，其余返回 409。

## M8 正式成绩管理

代码：`backend/app/services/grade_service.py`，路由 `backend/app/routers/grades.py`。

- `calculate_final_score(usual, final)`：`Decimal` 计算 `0.4×平时 + 0.6×期末`，
  `ROUND_HALF_UP` 保留两位小数。
- `get_grade_level(total)`：对**舍入后的总评**分级：
  `≥90 优 / ≥80 良 / ≥70 中 / <70 差`。
- 草稿：允许只录入一项；已发布成绩不可修改（409）。
- 发布：必须两项成绩齐全且都在 0–100 之间。
- 学生只能看到自己**已发布**的成绩（只读）。
- 作业平均分是百分制参考值（每份已批改作业 `score/total_score×100` 等权平均），
  没有已批改作业时为 `None`，不解释为 0 分。

## M4 学习行为分析

代码：`backend/app/services/analytics_service.py`，路由 `backend/app/routers/study_plans.py`。

- 学生：本人各课程的有效学习时长、近 7 天时长、活跃天数、章节完成率、
  作业提交率、已批改作业平均分、最近学习时间、提醒，以及近 30 天每日趋势。
- 教师：本人课程下每个学生的同一组指标。
- 权限：学生只能看自己；教师只能看本人课程。

## M6 个性化学习计划

代码：`backend/app/services/study_plan_service.py`。

规则：优先未完成章节、保持目录顺序、不重复已完成章节、预测风险高的课程提前、
按每日时间预算分配到具体日期、超长章节可拆分、未选课程只给建议不自动选课、
模型不可用时仍生成基础计划、全部完成时返回空状态。每日时间 10–600 分钟。

## 深度学习与业务数据联动

测试：`backend/tests/test_phase03b_dl_integration.py`（真实权重，不使用 mock）。

- 健康检查显示两个模型均为 `loaded`（真实权重文件非空）。
- 推荐结果中不出现已选课程：直接由数据库中的选课记录过滤。
- 预测接口返回的 6 个特征来自真实学习日志、章节进度、作业提交记录。
- 预测从不写入正式成绩。
- 权重缺失或损坏时降级：推荐退回热门推荐，预测返回 `model_unavailable`，接口不返回 500。
