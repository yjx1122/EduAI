# Phase 03A 编码与测试证据

本文件为课程报告“编码规则简介 / 代表性模块示例 / 白盒测试 / 黑盒测试”章节提供真实证据。
所有行号、复杂度与测试结果均来自当前源码与实际运行，不为了匹配旧设计中的数值而调整。

## 1. 编码规则简介

- 统一 UTF-8 源码，路径全部使用 `pathlib.Path`，不写死 C/D 盘或 `/opt/data/private`。
- 分层：`ml/models`（网络结构）→ `ml/training`（训练评估）→ `ml/inference`（推理）→ `backend/app/services`（业务）→ `backend/app/routers`（HTTP）。
- 算法与业务分离：路由函数只做参数校验和依赖注入，核心逻辑在 `*_service.py`。
- 每个服务返回结构化字典，字段名区分 `strategy` / `degraded` / `degrade_reason` / `model_version`。
- 禁止伪造：模型不可用或推理失败时返回明确原因，绝不返回随机结果。

## 2. 代表性模块示例

### 2.1 M3 推荐 `recommend_courses()`

- 源码：`backend/app/services/recommendation_service.py:138-197`
- 输入：`db`（SQLAlchemy 会话）、`student`（JWT 当前学生）、`top_k`（1-20）
- 输出：`items / strategy / degraded / degrade_reason / model_version / generated_at / candidate_count`
- 分支：参数校验 → 候选为空 → 行为不足 → 模型未加载 → 未知用户 → 模型打分 → 异常降级 → 二次异常兜底

### 2.2 M5 预测 `predict_course_score()`

- 源码：`backend/app/services/prediction_service.py`（`def predict_course_score` 起）
- 输入：`db`、`student`、`course_id`
- 输出：`course_id / course_title / level / level_label / confidence / probabilities / features / advice / model_version / generated_at / degraded / reason`
- 分支：课程不存在 → 未选课 → 正式成绩已公布 → 样本不足 → 模型缺失 → 推理异常 → 正常预测

### 2.3 学习建议 `generate_learning_advice()`

- 源码：`ml/inference/predictor.py`（`def generate_learning_advice`）
- 输入：六维特征字典 + 置信度；输出：四项条件布尔值、触发项、建议动作。
- C1 章节完成率 < 0.5；C2 近 7 天有效学习 < 60 分钟；C3 已批改作业均分 < 0.6；C4 置信度 < 0.5。
- 作业均分缺失（None）时 C3 恒为假，不当作 0 分。

## 3. 白盒测试：独立路径分析

### 3.1 环形复杂度（真实源码）

对 `recommend_courses` 使用 Python AST 统计判断结点（if / for / while / except / if 表达式 / 布尔运算的附加项）：

```
V(G) = 判断结点数 + 1 = 14   （AST 统计：backend/app/services/recommendation_service.py:138-197）
```

也可以用边点公式核算：把函数入口和各 return / raise 出口接到一个虚拟出口，则 `V(G) = E - N + 2` 结果相同。
旧设计中的 7 来自早期更简单的版本；当前实现增加了降级与异常兜底分支，因此重新核算为 14，未人为凑数。

### 3.2 基本独立路径

| 路径 | 场景 | 预期 | 对应测试 |
| --- | --- | --- | --- |
| P1 | top_k = 0 / 21 | 422 | `test_recommendation_top_k_out_of_range` |
| P2 | 没有候选课程 | 空列表 + `no_candidate` | `test_no_candidates_returns_empty` |
| P3 | 行为 < 5 条 | `cold_start` 热门降级 | `test_cold_start_with_few_behaviors` |
| P4 | 模型未加载 | `model_unavailable` | `test_model_unavailable_degrades` |
| P5 | 用户不在映射 | `unknown_user` | `test_unknown_user_degrades` |
| P6 | 正常 NeuMF 打分 | `strategy=neumf`、按分数降序、无重复、过滤已选 | `test_recommendation_top_k_boundaries`、`test_recommendation_filters_enrolled_courses`、`test_recommendation_scores_sorted_descending` |
| P7 | 推理抛异常 | `infer_error` 热门降级 | `test_infer_error_degrades` |
| P8 | 降级也失败 | 空列表 + `infer_error` | 异常兜底分支（防御性代码，未单独构造） |

## 4. 黑盒测试

### 4.1 等价类

| 输入 | 有效等价类 | 无效等价类 |
| --- | --- | --- |
| top_k | 1..20 的整数 | 0、21、-1、非整数（422） |
| 推荐行为次数 | 5 条及以上 → 个性化 | 0-4 条 → cold_start |
| 预测行为次数 | 10 条及以上 → 预测 | 0-9 条 → insufficient_data |
| 章节完成率 | (0, 1] | 0 → insufficient_data |
| 身份 | 已登录学生 | 未登录（401）、教师/管理员（403） |
| 课程 | 存在且已选 | 不存在（404）、未选（403） |
| 模型 | 已加载 | 缺失 → model_unavailable、异常 → infer_error |

### 4.2 边界值

| 变量 | 取值 | 期望 |
| --- | --- | --- |
| top_k | 0 / 1 / 10 / 20 / 21 | 422 / 200 / 200 / 200 / 422 |
| 推荐行为次数 | 4 / 5 / 6 | cold_start / 个性化 / 个性化 |
| 预测行为次数 | 9 / 10 / 11 | insufficient_data / 预测 / 预测 |
| 章节完成率 | 0 / 0.49 / 0.50 / 0.51 / 1 | 不足 / C1真 / C1假 / C1假 / C1假 |
| 作业得分率 | 0.59 / 0.60 / 0.61 | C3真 / C3假 / C3假 |
| 置信度 | 0.49 / 0.50 / 0.51 | C4真 / C4假 / C4假 |

对应测试：`ml/tests/test_inference.py::test_boundary_values`、`test_advice_conditions_table_all_16_combinations`、
`backend/tests/test_phase03a_ai.py::test_recommendation_top_k_boundaries`。

### 4.3 异常与其他场景

未登录（401）、角色越权（403）、课程不存在（404）、未选课（403）、模型缺失、推理异常、
正式成绩已公布、无可推荐课程 —— 均在 `backend/tests/test_phase03a_ai.py` 中。

区分说明：`test_recommendation_*` / `test_prediction_*` 为真实接口测试（真实数据库 + 真实模型）；
`test_cold_start_*`、`test_unknown_user_*`、`test_model_unavailable_*`、`test_infer_error_*`
为内部单元测试（替换服务层依赖构造分支）。

## 5. 实际测试结果

- 后端：`cd backend && pytest` → 89 passed（原 64 项全部保留，其中原来跳过的归档课程用例改为在独立测试库中真实构造）。
- 深度学习模块：`pytest ml/tests` → 39 passed。
- 覆盖率：`prediction_service.py` 语句覆盖 100%，`recommendation_service.py` 95%；
  `ml/inference/predictor.py` 100%（含分支）；`ml/inference/model_manager.py` 79%（含分支）。
