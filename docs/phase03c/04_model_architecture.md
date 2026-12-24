# 04 模型结构与训练配置

## 1. 成绩预测 MLP（线上：phase03c-v2）

```
输入 6 维特征
 → Linear(6, 64) → ReLU → Dropout(0.2)
 → Linear(64, 32) → ReLU → Dropout(0.2)
 → Linear(32, 4)            # logits，推理时 Softmax
```

- 参数 2 660，权重 10.6 KB。
- 损失 CrossEntropyLoss，类别权重为平方根逆频率 `w_c = sqrt(N / (K·n_c))`（仅训练集统计，归一化后使用）。
- 优化器 AdamW，lr 1e-3，weight_decay 1e-4，batch 128，最大 100 epoch，早停 patience 12，
  余弦学习率调度。
- 选择规则（实验前固定，只看验证集）：`S = 0.40·Macro-F1 + 0.30·Accuracy + 0.30·Weighted-F1`。
- 部署主种子 3407（不看测试集选种子）。
- 推理 CPU，单样本 batch=1 前向约 0.049 ms。

## 2. 推荐模型 NeuMF（phase03a-v1，本轮冻结）

```
GMF 分支：用户嵌入(16) ⊙ 课程嵌入(16) → 16 维
MLP 分支：[用户嵌入(32), 课程嵌入(32), 14 维行为特征] → Linear(78,128) → ReLU → Dropout(0.2)
          → Linear(128,64) → ReLU → Dropout(0.2) → Linear(64,32) → ReLU → Dropout(0.2)
融合：concat(16, 32) → Linear(48, 1) → logits（训练 BCEWithLogitsLoss，推理 sigmoid）
```

- 参数 119 377，用户 2 000，课程 60，行为特征 14 维。
- 本轮未修改权重、ID 映射、特征定义或配置（SHA256 与 Phase 03B 基线一致）。

## 3. 两模型隔离

- 权重文件独立：`mlp_best.pth` / `ncf_best.pth`。
- `ModelManager` 分别加载，任一失败不影响另一个。
- `model_config.json` 中 `mlp` 段与 `ncf` 段独立更新。
