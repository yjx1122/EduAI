# 成绩预测模块（MLP）黑盒测试素材

> 数据来源：`probe_api.py` 在独立测试库上通过真实 HTTP 请求（FastAPI TestClient）实测，
> 原始响应保存在 `probe_results.json`，判定表保存在 `decision_table.json`。
> 业务库 `data/eduai.db` 未被修改。

## 1. 接口契约（来自真实源码与实测）

| 项目 | 实际值 | 源码依据 |
| --- | --- | --- |
| HTTP 方法 | `GET` | `backend/app/routers/predictions.py:13` |
| API 路径 | `/api/v1/predictions/score` | `predictions.py:13` + `main.py` 的 `API_V1_PREFIX` |
| 请求参数 | `course_id`：query，整数，必填，`ge=1` | `predictions.py:15` |
| 请求头 | `Authorization: Bearer <JWT>` | `core/dependencies.py` |
| 角色权限 | 仅 `student` | `Depends(require_student)` |
| 成功状态码 | `200 OK` | 实测 |
| 异常状态码 | `401` 未登录 / `403` 角色或选课 / `404` 课程不存在 / `422` 参数非法 | 实测 |
| 响应包装 | `{code, message, data}`，成功时 `code=0, message="success"` | `schemas/common.py:8-11` |
| 业务降级 | 仍返回 `200`，`data.degraded=true` 且 `data.reason` 说明原因 | `prediction_service.py` |

### 1.1 `data` 字段

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `course_id` | int | 课程 ID |
| `course_title` | string | 课程标题 |
| `level` | int \| null | 0 差、1 中、2 良、3 优 |
| `level_label` | string \| null | 中文等级名 |
| `confidence` | float \| null | 最大类概率，保留 4 位 |
| `probabilities` | object \| null | 四类概率 |
| `features` | object \| null | 六维特征实际值 |
| `advice` | string[] | 学习建议 |
| `advice_detail` | object \| null | 触发的条件、建议动作、作业均分是否缺失 |
| `model_version` | string \| null | 如 `phase03c-v2` |
| `generated_at` | string | 生成时间 |
| `degraded` | bool | 是否降级 |
| `reason` | string \| null | `insufficient_data` / `model_unavailable` / `infer_error` / `official_grade_published` |

## 2. 业务规则的判断顺序（源码 `prediction_service.predict_course_score`）

```
1. 课程不存在                    -> raise AppError 404
2. 未选修（Enrollment 不存在或 dropped） -> raise AppError 403
3. 该课程已发布正式成绩           -> 200, reason=official_grade_published（不预测）
4. 有效学习行为 < 10 或 章节完成率 <= 0 -> 200, reason=insufficient_data
5. 模型未就绪                    -> 200, reason=model_unavailable
6. 推理抛异常                    -> 200, reason=infer_error
7. 正常                          -> 200, degraded=false, 返回四类概率与建议
```

关键点：第 3-6 步都是**降级而非报错**，HTTP 状态码仍是 200。这一点在报告中必须写明，
否则会被误认为“接口没有做异常处理”。

## 3. 等价类划分表

见 `equivalence_classes.csv`。输入条件共 8 个：

| 编号 | 输入条件 | 有效等价类 | 无效等价类 |
| --- | --- | --- | --- |
| IC1 | 登录状态 | EC1 携带有效 JWT | EC9 无 token / token 无效或过期 |
| IC2 | 用户角色 | EC2 学生 | EC10 教师 | 管理员 |
| IC3 | course_id 类型 | EC3 整数 | EC14 非整数 / 缺失 |
| IC4 | course_id 范围 | EC4 ≥ 1 | EC5 0 或负数 |
| IC5 | 课程是否存在 | EC6 存在 | EC11 不存在 |
| IC6 | 选课状态 | EC7 已选课（非 dropped） | EC12 未选课 / dropped |
| IC7 | 正式成绩 | EC13 未发布 | EC13b 已发布（业务上走降级分支） |
| IC8 | 数据充分性 | EC8 行为 ≥ 10 且完成率 > 0 | EC15 行为 < 10 或完成率 = 0 |
| IC9 | 模型状态 | EC16 正常加载 | EC17 未加载 / 推理异常 |
| IC10 | 学习行为 | EC18 可变化的数据 | EC19 行为变化（用于验证预测随数据变化） |

## 4. 边界值分析

见 `boundary_values.csv`。主要边界：

| 边界 | 下边界 | 有效范围 | 上边界 | 实测 |
| --- | --- | --- | --- | --- |
| `course_id` 最小值 | 0（无效） | 1 | 1（有效） | 0 → 422；1 → 200 |
| `course_id` 负数 | -5（无效） | — | — | 422 |
| 有效学习行为条数 | 9（不足） | 10 | 10（刚好） | 9 → insufficient_data；10 → 正常预测 |
| 章节完成率 | 0（不足） | > 0 | 0.0（刚好不足） | 12 条行为 + 完成率 0 → insufficient_data |

## 5. 黑盒测试用例与实际结果

见 `black_box_cases.csv`。汇总：

| 结果 | 数量 |
| --- | --- |
| 实际执行并通过 | 20 |
| 使用 Mock（已标注） | 2（BB-13、BB-14） |
| 未验证 | 0 |

## 6. 关于 Phase 03C 中案例 F 被预测为“差”的核实

`online_validation.json` 中的案例 F（`F_new_student`）输入为全零特征、作业均分为缺失，
底层的 `predict_level()` 输出“差”，置信度 0.843。

**这只说明底层前向函数的行为，不代表完整业务接口的结果。**
完整业务接口在第 4 步就会拦截：有效学习行为 < 10 且章节完成率为 0，
返回 `insufficient_data`，`level` 为 `null`，不会给出“差”。
本次实测 BB-08（刚选课无学习记录）与 BB-12（12 条行为但完成率 0）都返回 `insufficient_data`，
证实了这一点。

因此报告中不应把“新学生被预测为差”当作系统缺陷；正确的描述是
“数据不足时接口返回 insufficient_data，底层网络在全零输入下会输出差，但该结果不会展示给用户”。

## 7. 学习建议判定表（四项布尔条件 16 种组合）

规则来源：`ml/inference/predictor.py::evaluate_conditions`

- C1：章节完成率 < 0.5
- C2：近 7 天有效学习分钟 < 60（值缺失时不判定为真）
- C3：已批改作业均分 < 0.6（值缺失时不判定为真）
- C4：置信度 < 0.5

16 种组合的实测结果见 `decision_table.csv`（由真实函数 `evaluate_conditions` 与
`generate_learning_advice` 生成）。验证结论：4 个条件的取值与触发集合一一对应，
16 种组合全部覆盖且互不冲突；建议条数 = 触发条件数 + 1（“仅供参考”说明始终附带），
唯一例外是 C4 触发时其动作本身已含“仅供参考”，不重复追加。
