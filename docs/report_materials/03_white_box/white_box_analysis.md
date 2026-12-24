# 1.2.1 白盒测试：作业提交模块 submit_assignment()

被测代码：`backend/app/services/submission_service.py` 第 78-126 行（完整源码见 `submit_assignment_source.py`）。
本项目不使用手写链表或循环，主函数是纯分支结构，因此采用 McCabe 基本路径测试法。

> 本节所有数字都由脚本根据真实源码自动计算，可复现：
> - `python cfg_analysis.py`：构建控制流图，输出 `cfg_nodes.csv`、`cfg_edges.csv`、`independent_paths.csv`。
> - `python path_coverage.py`：用真实 pytest 运行的分支弧数据验证每条路径是否被实际执行，输出 `path_coverage.csv`。
> - `python plot_cfg.py`：绘制 `submit_assignment_cfg.png/.svg` 并生成 Mermaid 源码 `submit_assignment_cfg.mmd`。

## 1.2.1.1 作业提交模块独立路径分析

### (1) 基本块划分与结点编号

源码本身是顺序结构加 5 个 `if`、1 个 `try/except`、1 个条件表达式和 1 个短路 `or`，
因此直接把每条语句作为一个结点，得到 46 个结点（含入口 N1 与统一出口 N-1）。
完整清单见 `cfg_nodes.csv`，其中每行给出 `node_id, source_line, node_type, code, meaning`。

主干结点（节选，完整表见 CSV）：

| 结点 | 源码行 | 源码 | 含义 |
| --- | --- | --- | --- |
| N1 | 78 | `def submit_assignment(...)` | 函数入口 |
| N3 | 81 | `now = now or datetime.now()` 的 `or` 判定 | 短路布尔判定 |
| N4 | 81 | `now`（左操作数为真，短路） | 已传入 now |
| N5 | 81 | `datetime.now()`（最后操作数） | 未传入 now |
| N7 | 82 | `assignment = _published_assignment(...)` | 作业存在且已发布 |
| N8 | 83 | `_enrollment(...)` | 学生已选课 |
| N9 | 84 | `if assignment.status == "closed"` | 作业是否关闭 |
| N10 | 85 | `raise AppError("作业已关闭，不能提交", 409)` | 关闭则拒绝 |
| N11 | 86 | `text = validate_content(content)` | 内容校验 |
| N12 | 88 | `late = _is_late(...)` | 是否迟交 |
| N13 | 89 | `if late`（三目判定） | 状态二选一 |
| N14 / N15 | 89 | `"late"` / `"submitted"` | 两个取值 |
| N17 | 91 | `existing = db.query(...)` | 查已有提交 |
| N18 | 93 | `if existing is not None` | 是否重复提交 |
| N19 | 94 | `if existing.status == "graded"` | 是否已批改 |
| N20 | 95 | `raise ... 已批改` | 已批改拒绝 |
| N21-N26 | 96-101 | 更新 → commit → refresh → return | 重新提交成功 |
| N27-N28 | 103-107 | 构造 Submission → `db.add` | 首次提交 |
| N29 | 108 | `try:` | try 块入口 |
| N30 | 109 | `db.commit()` | 正常提交 |
| N31 | 110 | `except IntegrityError:` | 并发冲突处理 |
| N32-N33 | 112-113 | `rollback` → 重新查询 | 回退 |
| N34 | 115 | `if current is None` | 记录是否仍不存在 |
| N35 | 116 | `raise ... 提交失败` | 极端失败 |
| N36 | 117 | `if current.status == "graded"` | 并发期间被批改 |
| N37 | 118 | `raise ... 已批改` | 拒绝 |
| N38-N43 | 119-124 | 更新 → commit → refresh → return | 回退为更新 |
| N44-N45 | 125-126 | `refresh` → `return` | 正常首次提交返回 |
| N-1 | — | Exit | 统一出口 |

### (2) 控制流有向边清单

共 53 条边，完整清单见 `cfg_edges.csv`（`edge_id, from_node, to_node, edge_type`）。
主干边如下（`→` 表示有向边）：

```
N1→N2→N3
N3→N4（now 为真，短路）        N3→N5（now 为空，求值右操作数）
N4→N6                          N5→N6
N6→N7→N8→N9
N9→N10（关闭）                 N9→N11（未关闭）
N10→EXIT
N11→N12→N13
N13→N14（迟交）                N13→N15（准时）
N14→N16                        N15→N16
N16→N17→N18
N18→N19（已有记录）            N18→N27（首次提交）
N19→N20（已批改）              N19→N21（未批改）
N20→EXIT
N21→N22→N23→N24→N25→N26→EXIT
N27→N28→N29→N30→N44→N45→EXIT
N29→N31（commit 抛出 IntegrityError）
N31→N32→N33→N34
N34→N35（记录不存在）          N34→N36（记录存在）
N35→EXIT
N36→N37（已批改）              N36→N38（未批改）
N37→EXIT
N38→N39→N40→N41→N42→N43→EXIT
```

### (3) 程序控制流图

Mermaid 源码（与上面的结点/边完全一致，完整版见 `submit_assignment_cfg.mmd`）：

```mermaid
flowchart TD
    N1(["Entry: submit_assignment"])
    N3{"N3: if now or datetime.now() 短路判断"}
    N4["N4: now 为真，短路"]
    N5["N5: datetime.now()"]
    N9{"N9: if assignment.status == 'closed'"}
    N10["N10: raise 409 已关闭"]
    N13{"N13: if late"}
    N14["N14: 'late'"]
    N15["N15: 'submitted'"]
    N18{"N18: if existing is not None"}
    N19{"N19: if existing.status == 'graded'"}
    N20["N20: raise 409 已批改"]
    N29["N29: try"]
    N30["N30: db.commit()"]
    N31["N31: except IntegrityError"]
    N34{"N34: if current is None"}
    N35["N35: raise 409 提交失败"]
    N36{"N36: if current.status == 'graded'"}
    N37["N37: raise 409 已批改"]
    Nexit(["Exit"])

    N1 --> N3
    N3 --> N4
    N3 --> N5
    N4 --> N9
    N5 --> N9
    N9 --> N10
    N9 --> N13
    N10 --> Nexit
    N13 --> N14
    N13 --> N15
    N14 --> N18
    N15 --> N18
    N18 --> N19
    N18 --> N29
    N19 --> N20
    N19 --> N30
    N20 --> Nexit
    N29 --> N30
    N29 --> N31
    N30 --> Nexit
    N31 --> N34
    N34 --> N35
    N34 --> N36
    N35 --> Nexit
    N36 --> N37
    N36 --> Nexit
    N37 --> Nexit
```

> 上图为便于阅读的**主干简化图**：只保留了判定结点及其两条出边，把顺序语句块（如 N21-N26）折叠为边。
> 完整 46 结点/53 边的图见 `submit_assignment_cfg.png`（300 dpi）与 `submit_assignment_cfg.svg`，
> 二者由 `plot_cfg.py` 根据 `cfg_nodes.csv`/`cfg_edges.csv` 直接绘制，与 CSV 严格一致。
> 注意：简化图只用于阅读，复杂度计算使用的是完整图。

### (4) 结点数 N、边数 E、判定结点数 P

| 项目 | 数值 | 来源 |
| --- | --- | --- |
| 结点数 N | **46** | `cfg_nodes.csv` 行数（45 个语句结点 + 统一出口；入口即 N1） |
| 边数 E | **53** | `cfg_edges.csv` 行数 |
| 判定结点数 P | **8** | 5 个 `if` + 1 个 `except` + 1 个条件表达式 + 1 个短路 `or` |

判定明细（AST 自动统计）：

| 类型 | 数量 | 源码位置 |
| --- | --- | --- |
| `if` 语句 | 5 | 第 84、93、94、115、117 行 |
| `except` 处理器 | 1 | 第 110 行 |
| 条件表达式 `IfExp` | 1 | 第 89 行 |
| 短路布尔 `BoolOp (or)` | 1 | 第 81 行 |

### (5) 环形复杂度计算

| 方法 | 计算 | 结果 |
| --- | --- | --- |
| 边点法 | V(G) = E − N + 2 = 53 − 46 + 2 | **9** |
| 判定结点法 | V(G) = P + 1 = 8 + 1 | **9** |
| 独立路径基的秩 | 所有入口-出口路径的边向量矩阵的秩 | **9** |

三种口径完全一致：**V(G) = 9**。

### (6) 与 Phase 03B 汇报的 V(G)=10 的差异说明

Phase 03B 的文档（`docs/phase03b/white_box_testing.md`）报告 V(G) = 10，并说明 P = 9。
本次基于最终源码用程序重新统计，P = 8，V(G) = 9。差异原因是**统计口径**而非源码变化
（`submission_service.py` 自 Phase 03B 以来未改动）：

- Phase 03B 的 P = 9 把 N1 的 `or` 短路和 N7 的三目各算 1 个判定，再加上 5 个 `if`、1 个 `except`，
  同时把 `try` 也当成一个判定计入。
- 本次按 McCabe 标准口径：`try` 本身不是判定（它没有两条普通出边），
  真正的判定是 `except` 的异常边；短路 `or` 与三目各算 1 个判定。

两种口径都属于常见做法，但本次的口径可以用三种方法互相验证（边点法、判定法、路径基的秩都得到 9），
并且与 coverage.py 实测的 9 条分支弧一致，因此本报告采用 **V(G) = 9**。

### (7) 复合条件、短路运算、异常处理与统一出口的处理方式

| 情况 | 处理方式 | 理由 |
| --- | --- | --- |
| 复合条件 / 短路 `or`（第 81 行） | 拆成 1 个判定结点 + 2 条出边 | 短路意味着两个操作数并非都求值，是真实的分支 |
| 条件表达式（第 89 行） | 拆成 1 个判定 + 2 个取值结点 | 三目在字节码层面同样是分支 |
| 异常处理（`try/except`） | `try` 作为普通结点，`except` 作为判定，异常边从 `try` 内的 `commit` 指向处理器 | 项目中只有 `commit` 可能抛 `IntegrityError`，与 coverage 实测弧一致 |
| 统一出口 | 所有 `return` 与 `raise` 都连到同一个 Exit 结点 | McCabe 标准约定；这样 V(G)=E−N+2 才成立 |
| 辅助函数（`_enrollment` 等）内部的 `raise` | 不计入本函数 | 它们属于辅助函数自己的控制流，单独统计 |

## 1.2.1.2 作业提交模块测试用例设计

### (1) 基本独立路径表

由 `cfg_analysis.py` 按"边向量秩递增"贪心选出（最短路径优先），完整列表见 `independent_paths.csv`。
"实测覆盖"一列来自 `path_coverage.csv`，即真实 pytest 运行的分支弧数据。

| 路径 | 结点序列 | 路径触发条件 | 对应测试函数 | 预期结果 | 实际结果 |
| --- | --- | --- | --- | --- | --- |
| P1 | 1→2→3→4→6→7→8→9→10→-1 | 传入 now；作业已关闭 | `test_closed_assignment_rejects_submission` | 409 已关闭 | 409，实测覆盖 |
| P2 | 1→2→3→5→6→7→8→9→10→-1 | now=None；作业已关闭 | `test_closed_assignment_rejects_submission` | 409 已关闭 | 409，实测覆盖 |
| P3 | 1→2→3→4→6→7→8→9→11→12→13→14→16→17→18→19→20→-1 | now 传入；迟交；已有记录且已批改 | `test_resubmit_after_grading_rejected` | 409 已批改 | 409，实测覆盖 |
| P4 | 1→2→3→4→6→7→8→9→11→12→13→15→16→17→18→19→20→-1 | now 传入；准时；已有记录且已批改 | `test_resubmit_after_grading_rejected` | 409 已批改 | 409，实测覆盖 |
| P5 | 1→2→3→4→6→7→8→9→11→12→13→14→16→17→18→27→28→29→30→44→45→-1 | 首次提交；commit 成功 | `test_concurrent_first_submissions_keep_single_record` 等 17 个测试 | 200，创建记录 | 200，实测覆盖 |
| P6 | 1→2→3→4→6→7→8→9→11→12→13→14→16→17→18→19→21→22→23→24→25→26→-1 | 已有记录且未批改 | `test_resubmit_before_grading_updates_record` | 200，更新记录 | 200，实测覆盖 |
| P7 | 1→2→3→4→6→7→8→9→11→12→13→14→16→17→18→27→28→29→31→32→33→34→35→-1 | 并发后仍查不到记录 | **无对应测试** | 409 提交失败 | **未验证** |
| P8 | 1→2→3→4→6→7→8→9→11→12→13→14→16→17→18→27→28→29→31→32→33→34→36→37→-1 | 并发期间记录被批改 | `test_integrity_error_fallback_graded_conflict` | 409 已批改 | 409，实测覆盖 |
| P9 | 1→2→3→4→6→7→8→9→11→12→13→14→16→17→18→27→28→29→31→32→33→34→36→38→39→40→41→42→43→-1 | 并发冲突后回退为更新 | `test_integrity_error_fallback_updates_existing` | 200，更新内容 | 200，实测覆盖 |

路径独立性核验：9 条路径的边向量组成 9 行矩阵，其秩为 **9**，等于 V(G)，说明它们相互线性独立。

### (2) 路径覆盖统计（如实记录，不把未执行的测试标记为通过）

| 指标 | 数值 |
| --- | --- |
| 基本路径总数（V(G)） | 9 |
| 被真实测试执行到的路径 | **8** |
| 未覆盖的路径 | **1（P7）** |
| 路径覆盖率 | **8 / 9 = 88.9%** |

P7 未覆盖的原因：它要求 `IntegrityError` 回滚后重新查询仍返回 `None`，
即"插入失败但记录也不存在"。在 SQLite + 唯一约束的真实语义下几乎不可能发生，
现有测试也没有用 mock 构造这一状态。如实标记为**未验证**。

### (3) 白盒测试用例表

`实际 pytest 函数名称` 均来自 `backend/tests/` 的真实测试，实际结果来自本次运行（52 passed）。

| 用例编号 | 对应独立路径 | 测试目的 | 前置条件 | 具体输入 | 预期输出 | 实际输出 | 测试结果 | 实际 pytest 函数名称 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| WB-01 | P5 | 首次提交成功 | 已选课，作业已发布 | content="答案" | 200，status=submitted | 200，submitted | 通过 | `test_phase03b_assignments.py::test_grade_permissions_and_scores` |
| WB-02 | P6 | 未批改可重新提交并更新同一记录 | 已有一次提交，未批改 | 第二次 content="第二版" | 200，content=第二版，记录数=1 | 200，记录数 1 | 通过 | `test_resubmit_before_grading_updates_record` |
| WB-03 | P3/P4 | 已批改禁止重新提交 | 提交已被批改 | content="改一下" | 409 | 409 | 通过 | `test_resubmit_after_grading_rejected` |
| WB-04 | P1/P2 | 已关闭作业拒绝提交 | 作业 status=closed | content="关闭后提交" | 409 | 409 | 通过 | `test_closed_assignment_rejects_submission` |
| WB-05 | P9 | 并发首次提交冲突后回退为更新 | monkeypatch commit 抛 IntegrityError | content="我的内容" | 200，content=我的内容 | 200 | 通过 | `test_phase03b_services_unit.py::test_integrity_error_fallback_updates_existing` |
| WB-06 | P8 | 并发冲突且记录已批改 | 同上，插入的记录 status=graded | content="内容" | 409 | 409 | 通过 | `test_integrity_error_fallback_graded_conflict` |
| WB-07 | P7 | 并发冲突后记录仍不存在 | 构造"回滚后查询为空" | — | 409 提交失败 | 未构造 | **未验证** | （无） |
| WB-08 | P5（N13→N14） | 迟交标记 | 截止时间已过 | content="迟交内容" | 200，status=late | 200，late | 通过 | `test_late_submission_marked` |
| WB-09 | P5（N13→N15） | 截止时间边界：now == deadline 视为准时 | 直接调用 `_is_late` | 三个时间点 | False / True / False | 一致 | 通过 | `test_exact_deadline_is_on_time` |
| WB-10 | P5 | service 层边界：恰好截止 | 直接调用 submit_assignment，now=deadline | now=stored | status=submitted | submitted | 通过 | `test_submit_exact_deadline_is_on_time` |
| WB-11 | P5 | service 层边界：晚 1 秒 | now=deadline+1s | — | status=late | late | 通过 | `test_submit_one_second_late` |
| WB-12 | P5 | 空内容（含纯空白） | 作业已发布 | ""、"   "、"\n\t " | 422 | 422 | 通过 | `test_empty_content_rejected`（3 个参数） |
| WB-13 | P5 | 内容长度边界 | 作业已发布 | 1 / 4999 / 5000 / 5001 | 200 / 200 / 200 / 422 | 一致 | 通过 | `test_content_length_boundary`（4 个参数） |
| WB-14 | P5 | 未选课学生提交 | 新学生未选课 | content="x" | 403 | 403 | 通过 | `test_unenrolled_student_cannot_submit` |
| WB-15 | P5 | 草稿作业不可提交 | assignment.status=draft | content="内容" | 409 | 409 | 通过 | `test_draft_assignment_not_submittable` |
| WB-16 | P5 | 作业不存在 | assignment_id=999999 | content="x" | 404 | 404 | 通过 | `test_assignment_not_found` |
| WB-17 | P5 | 并发首次提交只保留一条记录 | 6 线程同时提交 | 6 个请求 | ≥1 个 200，记录数=1 | 满足 | 通过 | `test_concurrent_first_submissions_keep_single_record` |

统计：17 个用例中 **16 个通过、1 个未验证（WB-07）**，没有失败的用例。

### (4) 辅助函数 validate_content 的白盒分析

判定：`not text`（空串或纯空白）、`len(content) > 5000`，V(G) = 4。
独立路径：空内容 / 纯空白 / 长度超限 / 合法内容，分别对应
`test_empty_content_rejected`（3 个参数）与 `test_content_length_boundary`（4 个参数），4 条路径全部覆盖。

### (5) 语句与分支覆盖率（coverage.py 实测）

| 文件 | 语句数 | 分支数 | 覆盖率 | 未覆盖行 |
| --- | --- | --- | --- | --- |
| `submission_service.py` | 129 | 38 | **95%** | 74、116、144、222-224 |
| `prediction_service.py` | 74 | 22 | **99%** | 分支 56→64 |
| `recommendation_service.py` | 100 | 18 | **95%** | 141、185、191-193 |

未覆盖的 116 行正是 P7 对应的 `raise AppError("提交失败，请重试", 409)`，与路径覆盖结论一致。

### (6) 全部函数的环形复杂度汇总（AST 自动统计）

| 函数 | V(G) |
| --- | --- |
| `_is_late` | 1 |
| `_enrollment` | 2 |
| `list_my_submissions` | 2 |
| `get_my_submission` | 2 |
| `_published_assignment` | 3 |
| `list_submissions` | 3 |
| `_serialize` | 4 |
| `validate_content` | 4 |
| `student_assignments` | 4 |
| **`submit_assignment`** | **9** |
| `grade_submission` | 11 |
