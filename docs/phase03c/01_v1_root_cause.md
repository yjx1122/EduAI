# 01 V1 数据生成机制的根本原因

数据来源 `ml/results/phase03c/baseline_online_audit.json`、`feature_distribution_v1.csv`，
代码基线 `ml/baselines/phase03b/config/generate_demo_data.py`（V1 原样保留，未修改）。

## 1. 现象

| 数据 | 章节完成率 最大值 | 标准差 | 均值 |
| --- | --- | --- | --- |
| V1 训练集 | 0.2 | 0.00149 | ≈ 0 |
| 当前业务库 | 1.0 | 0.281 | 0.439 |

标准化参数在 V1 训练集拟合：均值 1.58e-05，标准差 0.00178。
业务库中 0.5 的完成率标准化后为 ≈ 281，0.86 时为 ≈ 481。

## 2. 根因定位

文件：`ml/data/generate_demo_data.py`
函数：`generate`
行号（Phase 03B 冻结版本，见 `ml/baselines/phase03b/config/generate_demo_data.py`）：

- 第 140-147 行：每个学习会话随机挑一个章节：
  `chapter = int(rng.integers(0, chapter_count))`
- 第 148 行：每次会话的进度增量固定很小：
  `delta = float(rng.uniform(0.05, 0.2))`
- 第 155 行：`chapter_progress[chapter] += delta`
- 第 156 行：`completed_ratio = float(np.clip(chapter_progress.mean(), 0, 0.98))`

离线特征 `six_dim_features`（`ml/data/feature_engineering.py` 第 93-97 行）只有单章累计
`progress_delta >= 1.0` 才计为完成。

实测（V1 原始数据）：

- 每章平均会话数 1.75，每次进度 0.05-0.2。
- 103 353 个学生-课程-章节中，累计达到 1.0 的仅 **0.027%**（最大累计 1.32）。
- 因此训练样本的完成率几乎全部为 0，仅个别样本为 0.2。

## 3. 问题分类

| 类别 | 是否成立 | 说明 |
| --- | --- | --- |
| A 确定性程序错误 | 部分是 | 章节挑选与会话推进不相关：同一章可以反复加进度，也可以长期无人学习；学习时间与章节完成之间没有因果关系 |
| B 不合理模拟参数 | 是 | 单次进度增量 0.05-0.2，与真实一次学习可完成一章的行为不符；学习会话数过少 |
| C 模拟机制不符合学习过程 | 是 | 没有“已投入时间 → 掌握章节”的机制，完成率不是学习过程的结果 |
| D 业务/模拟分布偏移 | 是（结果） | 业务库完成率 0-1，训练数据 0-0.2 |
| E 训练/在线特征口径不一致 | 否 | Phase 03B 已验证同一函数、最大差异 0；在线单独使用 `completed_chapters` |

## 4. 为什么置信度饱和为 1.0

单个特征被标准化放大数百倍后，MLP 第一层权重把 logits 推到数百量级，
softmax 饱和为 1.0。这是数据分布问题的下游表现，不是 softmax 或显示精度的问题。

## 5. 修复方案（本轮执行）

1. V1 不变，保留可复现性。
2. 新建 `ml/data/generate_education_v2.py`：按天模拟学习过程，
   章节只有在累计有效学习分钟达到该章需求时才完成（进度与分钟严格对应）。
3. 六维特征仍由同一 `six_dim_features` 计算，在线与离线口径一致。
4. 不使用裁剪或人为截断概率掩盖问题。
