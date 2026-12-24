# 报告图片索引

> 全部为真实产物：要么来自 Phase 03C 的实际实验结果，要么依据真实源码结构绘制，
> 要么是系统的真实运行截图。没有合成或伪造的运行画面。
>
> 格式：PNG（300 dpi，白底，中文正常显示，适合 A4 Word 文档）。补绘的 3 张结构图同时提供 SVG。

| 序号 | 文件 | 含义 | 数据来源 | 是否真实运行 |
| --- | --- | --- | --- | --- |
| 1 | `fig_arch_system.png` | 系统整体架构（前端、路由、服务、ML、数据库、模型产物） | 由 `make_diagrams.py` 依据真实目录结构与调用关系绘制 | 结构图（非运行画面） |
| 2 | `fig12_neumf_structure.png` | NeuMF 网络结构（GMF + MLP 双塔） | Phase 03C 正式实验图 `ml/results/phase03c/figures/` | 依据真实模型配置 |
| 3 | `fig_flow_recommendation.png` | NeuMF 推荐业务流程 | `make_diagrams.py` 依据 `recommendation_service.py` 绘制 | 结构图（非运行画面） |
| 4 | `fig04_mlp_structure.png` | MLP 网络结构 6→64→32→4 | Phase 03C 正式实验图 | 依据真实模型配置 |
| 5 | `fig_flow_prediction.png` | MLP 成绩预测业务流程 | `make_diagrams.py` 依据 `prediction_service.py` 绘制 | 结构图（非运行画面） |
| 6 | `fig_cfg_submit_assignment.png` | 作业提交 `submit_assignment()` 控制流图 | `03_white_box/plot_cfg.py` 依据 `cfg_nodes.csv`/`cfg_edges.csv` 绘制 | 依据真实源码 |
| 7 | `fig13_ncf_metrics.png` | NeuMF 与 Popularity 基线性能对比 | Phase 03C 正式实验图 | 是（真实评估） |
| 8 | `fig06_algorithm_comparison.png` | MLP 与各分类算法性能对比 | Phase 03C 正式实验图 | 是（真实评估） |
| 9 | `fig07_confusion_matrix.png` | D2 最终混淆矩阵 | Phase 03C 正式实验图 | 是（真实评估） |
| 10 | `fig05_training_curve.png` | 训练损失与验证损失曲线 | Phase 03C 正式实验图 | 是（真实训练） |
| 11 | `fig10_online_before_after.png` | 在线预测优化前后对比 | Phase 03C 正式实验图 | 是（真实在线分布） |
| 12 | `screenshot_01_login.png` | 登录页真实运行截图 | `docs/screenshots/` | 是（真实浏览器截图） |
| 13 | `screenshot_02_student_dashboard.png` | 学生首页真实运行截图 | `docs/screenshots/` | 是（真实浏览器截图） |
| 14 | `screenshot_07_system_status.png` | 系统状态页真实运行截图 | `docs/screenshots/` | 是（真实浏览器截图） |

## 关于“是否来自真实运行”的说明

- **真实运行**：第 7-11 项来自实际训练与评估脚本的输出；第 12-14 项是真实浏览器的运行截图。
- **依据真实源码绘制**：第 1、3、5、6 项是结构图/流程图/控制流图，由脚本根据源码绘制，
  不是运行截图，但内容与源码一一对应。
- 没有生成任何虚假的运行截图。

## 其他可用图片

`ml/results/phase03c/figures/` 中还有以下正式图，可按需要补充：
`fig01_chapter_ratio_v1_vs_v2`、`fig02_feature_distribution`、`fig03_level_distribution`、
`fig08_per_class_metrics`、`fig09_reliability_curve`、`fig11_business_dynamics`。
