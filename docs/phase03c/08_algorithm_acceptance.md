# 08 核心算法验收

## 1. 部署

| 项目 | 内容 |
| --- | --- |
| 线上成绩预测版本 | `phase03c-v2` |
| 权重 | `ml/artifacts/mlp_best.pth`，SHA256 `95b004c5…ac5` |
| 候选产物 | `ml/artifacts/phase03c_candidate/`（权重、scaler、feature_schema、preprocessing_config、calibration、metrics、manifest） |
| 配套配置 | `ml/artifacts/model_config.json` 的 `mlp` 段；`ncf` 段保持 `phase03a-v1` |
| 加载状态 | loaded（真实冒烟前向通过） |
| 推理设备 | CPU，batch=1 约 0.049 ms；API 中位 15 ms，P95 24 ms |
| 回滚 | `ml/baselines/phase03b/rollback/` 覆盖回 `ml/artifacts/` 并重启后端 |

## 2. 自动化测试

| 项目 | 结果 |
| --- | --- |
| 后端原有用例 | 190 passed / 2 skipped |
| 两个 skip 原因 | ① 演示课程 1 属于当前教师，无法构造越权场景；② 演示课程尚未发布正式成绩 |
| 处理 | 在独立测试库中构造数据后恢复为真实断言 |
| 后端最终 | 192 passed / 0 skipped / 0 failed |
| ML 原有用例 | 39 passed |
| ML 新增 | 16（`ml/tests/test_phase03c.py`） |
| ML 最终 | 55 passed |
| 两次完整运行 | 结果一致 |

## 3. 验收清单

| 项目 | 状态 | 说明 |
| --- | --- | --- |
| PROJECT_PATH_VERIFICATION | PASS | 项目根目录确认 |
| PROJECT_ISOLATION | PASS | 所有操作限于项目目录 |
| PHASE03B_BASELINE_PROTECTION | PASS | `ml/baselines/phase03b/` + 数据库备份 |
| V1_ROOT_CAUSE_IDENTIFICATION | PASS | 见 01_v1_root_cause.md |
| V2_DATA_GENERATION | PASS | 3 000 学生 / 60 课程 |
| V2_DATA_QUALITY | PASS | 时间顺序、作业时间、分数范围、等级规则全部一致 |
| FEATURE_CONSISTENCY | PASS | 离线与在线同一函数，结果一致 |
| TEMPORAL_LEAKAGE_CHECK | PASS | 截点后信息不进入特征；正式成绩不影响输入 |
| STUDENT_SPLIT_ISOLATION | PASS | 训练/验证/测试/确认集无交集 |
| MLP_REAL_TRAINING | PASS | 真实训练，权重保存并重新加载 |
| MLP_FAIR_EVALUATION | PASS | 相同划分与预处理，基线未削弱 |
| MLP_MULTI_SEED_VALIDATION | PASS | 3 个种子，Macro-F1 0.6159 ± 0.0007 |
| MLP_CALIBRATION | PASS | ECE 0.027，T=1.0 未改善，未采用 |
| ONLINE_PREDICTION_DISTRIBUTION | PASS | 四级均出现，置信度 0.529，最大 \|z\| 2.79 |
| BUSINESS_MODEL_INTEGRATION | PASS | 行为变化引起预测变化，成绩发布阻断预测 |
| NCF_ID_ALIGNMENT | PASS | 无 ID 冲突，映射未修改 |
| NCF_PERSONALIZATION | PASS | 类别历史变化会改变评分 |
| NCF_REGRESSION | PASS | 指标与权重未变 |
| MODEL_SAVE_RELOAD | PASS | 单元测试覆盖 |
| CPU_INFERENCE | PASS | 在线使用 CPU |
| AUTOMATED_TESTS | PASS | 192 + 55，两次一致 |
| ALGORITHM_DOCUMENTATION | PASS | `docs/phase03c/` 与 13 张图 |
| CORE_ALGORITHM_SUBMISSION_READINESS | PASS | 核心算法可提交 |
| FULL_PROJECT_SUBMISSION_READINESS | PARTIAL | 前端整合、报告排版等后续工作未完成 |

## 4. 总体状态

**PHASE_03C_PASS**（核心算法与在线验证全部通过；整体交付为 PARTIAL，因为本轮不包含前端与最终打包）。
