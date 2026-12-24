# 深度学习模块：NCF 智能推荐 + MLP 成绩预测

本目录实现《基于深度学习的在线教育管理系统》的核心算法（Phase 03A）。

## 模型

| 模块 | 模型 | 任务 | 权重 |
| --- | --- | --- | --- |
| M3 智能课程推荐 | NeuMF（GMF + MLP + 行为辅助特征） | 预测学生对课程的偏好 | `artifacts/ncf_best.pth` |
| M5 学习效果评估 | MLP（6 -> 64 -> 32 -> 4） | 预测最终成绩等级（差/中/良/优） | `artifacts/mlp_best.pth` |

## 数据

- 优先核查公开教育数据集（OULAD / MOOCCubeX / EdNet / ASSISTments）；本环境无法联网下载且字段与当前业务不匹配，因此使用可复现的模拟教育数据，标记为 `SYNTHETIC_EDUCATIONAL_DATA`（seed=3407）。
- 生成时只读现有业务库中的学生与课程 ID，额外用户/课程使用独立 ID 命名空间（900000+ / 800000+）。
- 成绩预测样本统一以课程周期 60% 处为预测时间截点，截点之后的数据绝不作为输入。

## 训练

在项目根目录：

```bash
python -m ml.run_training              # 全部步骤
python -m ml.run_training --steps ncf  # 只训练推荐模型
python -m ml.data.generate_demo_data   # 重新生成模拟数据
python -m ml.data.prepare_dataset      # 重新划分数据集
python -m ml.training.plot_results     # 重新绘图
```

依赖：`torch numpy pandas scikit-learn matplotlib joblib`。GPU 可用时自动训练，推理固定 CPU。

## 目录

```
ml/
├── config.py            # 路径、随机种子、超参数（全部相对路径）
├── data/                # 模拟数据、特征工程、数据集划分
├── models/              # NeuMF 与 ScoreMLP 网络定义
├── training/            # 训练、基线、指标、绘图
├── inference/           # 模型管理、推荐、预测、性能基准
├── artifacts/           # 权重、ID 映射、特征 schema、标准化参数、模型配置
├── results/             # 指标 JSON、训练历史 CSV、图表、日志
└── tests/               # 模型/数据/推理/训练工具测试
```

## 原则

1. 模型未训练或加载失败时，后端健康检查返回真实状态（`not_found` / `load_failed`），不得伪造已加载。
2. 规则排序不得标记为深度学习推荐。
3. AI 预测成绩与正式成绩严格分离，模型不修改 `grades` 表。
4. 训练数据不写回业务数据库；在线推荐只返回数据库中真实存在的已发布课程。
