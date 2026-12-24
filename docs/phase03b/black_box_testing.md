# 黑盒测试设计说明（Phase 03B）

被测功能（不参考内部实现，只依据需求与接口说明）：

1. **F1 学生提交作业**：`POST /api/v1/student/assignments/{id}/submissions`
2. **F2 教师批改作业**：`POST /api/v1/teacher/submissions/{id}/grade`
3. **F3 正式成绩计算**：总评 = 0.4×平时 + 0.6×期末；等级 90/80/70 分界

## 1. 等价类划分

### F1 提交作业

| 输入项 | 有效等价类 | 无效等价类 |
| --- | --- | --- |
| 登录身份 | E1 学生且已选课 | I1 未登录；I2 非学生角色；I3 学生但未选课 |
| 作业 | E2 存在且已发布、未关闭 | I4 不存在；I5 草稿；I6 已关闭 |
| 提交内容 | E3 长度 1–5000 的非空白文本 | I7 空串；I8 全空白；I9 长度 > 5000 |
| 时间 | E4 早于或等于截止时间；E5 晚于截止时间但未关闭 | — |
| 已有提交 | E6 无提交；E7 已有未批改提交（允许覆盖） | I10 已有已批改提交 |

### F2 批改

| 输入项 | 有效等价类 | 无效等价类 |
| --- | --- | --- |
| 身份 | E1 课程所属教师 | I1 学生；I2 其他教师；I3 未登录 |
| 提交记录 | E2 存在且未批改 | I4 不存在；I5 已批改 |
| 分数 | E3 0 ≤ score ≤ total_score 的有限数 | I6 < 0；I7 > total_score；I8 NaN/Inf |
| 评语 | E4 省略或 ≤ 1000 字符 | I9 > 1000 字符 |

### F3 成绩计算

| 输入 | 有效等价类 | 无效等价类 |
| --- | --- | --- |
| 平时/期末 | E 0–100 内的数值 | I 负数、> 100、None、NaN |

## 2. 边界值分析

### F1 内容长度（MAX = 5000）

| 值 | 期望 | 用例 |
| --- | --- | --- |
| -1 / 0（空） | 422 | `test_empty_content_rejected` |
| 1 | 200 | `test_content_length_boundary[1]` |
| 4999 | 200 | `test_content_length_boundary[4999]` |
| **5000（边界）** | 200 | `test_content_length_boundary[5000]` |
| **5001（边界+1）** | 422 | `test_content_length_boundary[5001]` |

### F1 时间（deadline）

| 值 | 期望 | 用例 |
| --- | --- | --- |
| now < deadline | 准时 submitted | 常规提交用例 |
| **now == deadline** | 准时 submitted | `test_submit_exact_deadline_is_on_time` |
| **now == deadline + 1s** | 迟交 late | `test_submit_one_second_late` |
| now > deadline | 迟交 late | `test_late_submission_marked` |

### F2 分数（total_score = 100）

| 值 | 期望 | 用例 |
| --- | --- | --- |
| -1 | 422 | `test_grade_permissions_and_scores` |
| **0（下边界）** | 200 | 等价类 E3（已由计算函数覆盖） |
| 92.5 | 200 | `test_grade_permissions_and_scores` |
| **100（上边界）** | 200 | 同上结构 |
| 101 | 422 | `test_grade_permissions_and_scores` |

### F3 等级分界

| 总评 | 等级 | 用例 |
| --- | --- | --- |
| 69.99 | poor | `test_grade_level_boundaries` |
| **70** | medium | `test_grade_level_boundaries` |
| 79.99 | medium | `test_grade_level_boundaries` |
| **80** | good | `test_grade_level_boundaries` |
| 89.99 | good | `test_grade_level_boundaries` |
| **90** | excellent | `test_grade_level_boundaries` |
| 89.996（舍入后 90.00） | excellent | `test_grade_level_uses_rounded_score` |

## 3. 判定表

### 3.1 提交作业（基于 submit_assignment 的判定组合）

条件：C1 作业存在；C2 已发布；C3 已选课；C4 未关闭；C5 内容合法；C6 已有提交；C7 已有提交已批改。

| 规则 | C1 | C2 | C3 | C4 | C5 | C6 | C7 | 动作 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R1 | F | – | – | – | – | – | – | 404 作业不存在 |
| R2 | T | F（草稿） | – | – | – | – | – | 409 尚未发布 |
| R3 | T | T | F | – | – | – | – | 403 未选课 |
| R4 | T | T | T | F | – | – | – | 409 已关闭 |
| R5 | T | T | T | T | F | – | – | 422 内容非法 |
| R6 | T | T | T | T | T | T | T | 409 已批改 |
| R7 | T | T | T | T | T | T | F | 200 覆盖提交 |
| R8 | T | T | T | T | T | F | – | 200 新建提交 |

用例映射：R1 `test_assignment_not_found`；R2 `test_draft_assignment_not_submittable`；
R3 `test_unenrolled_student_cannot_submit`；R4 `test_closed_assignment_rejects_submission`；
R5 `test_empty_content_rejected`/`test_content_length_boundary`；
R6 `test_resubmit_after_grading_rejected`；R7 `test_resubmit_before_grading_updates_record`；
R8 多个常规提交用例。

### 3.2 批改与发布

| 规则 | 提交存在 | 未批改 | 分数合法 | 动作 |
| --- | --- | --- | --- | --- |
| G1 | F | – | – | 404 |
| G2 | T | F | – | 409 |
| G3 | T | T | F | 422 |
| G4 | T | T | T | 200 已批改 |

| 规则 | 成绩记录存在 | 两项成绩齐全 | 未发布 | 动作 |
| --- | --- | --- | --- | --- |
| P1 | F | – | – | 404 |
| P2 | T | F | – | 409 |
| P3 | T | T | F | 409 |
| P4 | T | T | T | 200 发布成功 |

## 4. 用例与需求对照

| 需求 | 测试文件 |
| --- | --- |
| 教师创建/发布/关闭作业 | `tests/test_phase03b_assignments.py` |
| 学生提交/重交/查看 | 同上 |
| 批改与统计 | 同上 + `test_phase03b_services_unit.py` |
| 正式成绩计算/发布/查询 | `tests/test_phase03b_grades.py` |
| 学习计划与分析 | `tests/test_phase03b_plans_analytics.py` |
| DL 与业务联动 | `tests/test_phase03b_dl_integration.py` |
