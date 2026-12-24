# 03 特征工程与预处理协议

## 1. 六维特征（保持不变）

| 特征 | 单位 | 范围 | 缺失规则 |
| --- | --- | --- | --- |
| total_effective_minutes | 分钟 | [0, ∞) | 无记录时为 0 |
| recent_7d_minutes | 分钟 | [0, ∞) | 0 |
| completed_chapter_ratio | 比例 | [0, 1] | 无章节时为 0 |
| active_days_14d | 天 | [0, 14] | 0 |
| assignment_submission_rate | 比例 | [0, 1] | 无已发布作业时缺失 |
| graded_assignment_mean_score | 得分率 | [0, 1] | 无已批改作业时缺失，不当作 0 |

同一函数 `ml/data/feature_engineering.py::six_dim_features` 同时用于离线训练与在线推理。

## 2. 时间截点

- 训练：只使用课程时间 60% 之前的日志、已发布作业、截点前已批改的作业。
- 在线：以“现在”为截点（day < cutoff）。
- 恰好位于截点的事件被排除（严格小于）。
- 截点前提交但截点后批改的作业计为已提交、不计入已批改均分。

自动化测试：`ml/tests/test_phase03c.py::test_boundary_event_at_cutoff_is_excluded`、
`test_submitted_before_cutoff_but_graded_after_is_not_counted`、
`test_v2_no_future_information_leakage`。

## 3. 预处理

`median impute (train only) → z-score (train only)`。

- 仅训练集（60% 截点）拟合，验证/测试/确认集/在线共用同一参数。
- 不裁剪数值，不做 log1p：V2 特征分布正常（见 data_quality），
  无长尾极端值（学习分钟 P95 约 1 801，最大约 4 656）。
- 保存：`ml/artifacts/phase03c_candidate/{feature_schema,preprocessing_config,scaler,model_config}.json`。

## 4. 一致性验证

同一份原始事件分别经过离线与在线路径，原始特征、标准化特征与模型输出完全一致
（`test_offline_and_online_feature_extraction_agree`，Phase 03B 诊断中最大差异为 0）。
