# 白盒测试设计说明（Phase 03B）

被测核心函数：`backend/app/services/submission_service.py::submit_assignment()`（学生提交作业）。
辅助函数：`validate_content()`、`grade_submission()`、`grade_service.calculate_final_score()`、`get_grade_level()`。

## 1. 控制流图（submit_assignment）

节点编号按代码顺序（`submit_assignment` 第 78–126 行）：

| 节点 | 语句 |
| --- | --- |
| N1 | `now = now or datetime.now()`（短路判断） |
| N2 | `assignment = _published_assignment(...)` |
| N3 | `_enrollment(...)` |
| N4 | `if assignment.status == "closed"` |
| N5 | `raise 作业已关闭` |
| N6 | `text = validate_content(content)` |
| N7 | `late = _is_late(...)`；`new_status = "late" if late else "submitted"` |
| N8 | `existing = query(...)` |
| N9 | `if existing is not None` |
| N10 | `if existing.status == "graded"` |
| N11 | `raise 已批改` |
| N12 | 更新 existing → commit → refresh → return |
| N13 | 构造 submission；add |
| N14 | `try: db.commit()` |
| N15 | `except IntegrityError` |
| N16 | `if current is None` |
| N17 | `raise 提交失败` |
| N18 | `if current.status == "graded"` |
| N19 | `raise 已批改` |
| N20 | 更新 current → commit → refresh → return |
| N21 | `db.refresh(submission)` → return |

边（E）：入口→N1→N2→N3→N4；N4→N5（真）、N4→N6（假）；N6→N7→N8→N9；
N9→N10（真）、N9→N13（假）；N10→N11（真）、N10→N12（假）；N12→出口；
N13→N14；N14→N21（成功）、N14→N15（异常）；N15→N16；N16→N17（真）、N16→N18（假）；
N18→N19（真）、N18→N20（假）；N20→出口；N21→出口；N5、N11、N17、N19→异常出口。
另加 N1 内部短路分支（now 为空时走右操作数）与 N7 的三目分支。

节点数 N = 27（含入口/出口），边数 E = 35，判定结点 P = 9
（5 个 if + 1 个 except + 1 个 if 表达式 + 1 个 `or` 短路）。

## 2. 环形复杂度

| 方法 | 计算 | 结果 |
| --- | --- | --- |
| 判定结点法 | V(G) = P + 1 = 9 + 1 | **10** |
| 边点法 | V(G) = E − N + 2 = 35 − 27 + 2 | **10** |
| 区域法 | 平面图封闭区域数（含外部区域） | **10** |

三种方法结果一致，与 AST 自动统计（`ast` 遍历 If/ExceptHandler/IfExp/BoolOp）得到的 **V(G)=10** 相同。
V(G)=10 表示至少有 10 条独立路径，需要至少 10 个测试用例才能达到路径覆盖。

## 3. 独立路径（基本路径集）与用例映射

| 路径 | 经过的判定组合 | 对应测试 |
| --- | --- | --- |
| P1 | N1 左操作数 → N4 假 → N9 真 → N10 真 | `test_resubmit_after_grading_rejected` |
| P2 | N1 左操作数 → N4 假 → N9 真 → N10 假（准时） | `test_resubmit_before_grading_updates_record` |
| P3 | N1 左操作数 → N4 假 → N9 假 → commit 成功 | `test_student_sees_published_assignment` 后的首次提交 |
| P4 | N4 真 → N5 | `test_closed_assignment_rejects_submission` |
| P5 | N9 假 → N14 异常 → N16 真 → N17 | `test_integrity_error_fallback_updates_existing`（并发模拟） |
| P6 | N9 假 → N14 异常 → N16 假 → N18 真 → N19 | `test_integrity_error_fallback_graded_conflict` |
| P7 | N9 假 → N14 异常 → N16 假 → N18 假 → N20 | `test_concurrent_first_submissions_keep_single_record` |
| P8 | N7 三目真分支（迟交） | `test_late_submission_marked`、`test_submit_one_second_late` |
| P9 | N7 三目假分支（准时，含边界 now == deadline） | `test_submit_exact_deadline_is_on_time`、`test_exact_deadline_is_on_time` |
| P10 | N1 右操作数（now=None，使用当前时间） | 接口测试全部走此分支（未传 now） |

覆盖率：10 / 10 条基本路径均有对应用例。

## 4. validate_content 的白盒分析

判定：`not text`（空串/空白）、`len(content) > 5000`。V(G) = 4（1 + 2 个 if + `or` 短路 1）。
独立路径：空内容 / 全空白 / 长度超限 / 合法内容。
对应用例：`test_empty_content_rejected`（""、"   "、"\n\t "）、
`test_content_length_boundary`（1、4999、5000、5001）。

## 5. 循环复杂度汇总（自动统计）

| 函数 | V(G) | 说明 |
| --- | --- | --- |
| `_is_late` | 1 | 无分支 |
| `validate_content` | 4 | |
| `submit_assignment` | 10 | 核心函数 |
| `grade_submission` | 13 | 含权限、分数校验、条件更新 |
| `calculate_final_score` | 5 | 纯函数 |
| `get_grade_level` | 5 | 纯函数 |
| `save_grade_draft` | 8 | |
| `publish_grade` | 7 | |

V(G) ≤ 10 的函数结构清晰；`grade_submission` 为 13，主要来自防御式参数校验，
已被 `test_grade_permissions_and_scores`、`test_grade_submission_not_found`、
`test_grade_already_graded_direct_call` 等覆盖。
