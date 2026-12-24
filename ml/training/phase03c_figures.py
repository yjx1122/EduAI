"""Phase 03C 技术图表（真实实验数据，中文正常显示，300dpi PNG + SVG）。

数据来源：
- ml/results/phase03c/baseline_online_audit.json / online_validation.json / mlp_experiments_v2.json
- ml/results/phase03c/data_quality/data_quality.json
- ml/results/ncf_metrics.json
输出：ml/results/phase03c/figures/
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np

from ml.config import ML_DIR, RESULTS_DIR

FONT_DIR = ML_DIR / "assets" / "fonts"
for font_file in FONT_DIR.glob("*.otf"):
    fm.fontManager.addfont(str(font_file))
plt.rcParams.update({
    "font.family": "Noto Sans CJK SC", "axes.unicode_minus": False, "figure.facecolor": "white",
    "axes.facecolor": "white", "savefig.facecolor": "white", "axes.grid": True,
    "grid.alpha": 0.25, "axes.spines.top": False, "axes.spines.right": False,
})
COLORS = ["#4C78A8", "#F58518", "#54A24B", "#E45756", "#72B7B2", "#B279A2"]
LEVELS = ["差", "中", "良", "优"]

OUT_DIR = RESULTS_DIR / "phase03c"
FIG_DIR = OUT_DIR / "figures"
DATA_DIR = OUT_DIR / "figure_data"


def save(fig, name):
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG_DIR / (name + ".png"), dpi=300, bbox_inches="tight")
    fig.savefig(FIG_DIR / (name + ".svg"), bbox_inches="tight")
    plt.close(fig)


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    audit = json.loads((OUT_DIR / "baseline_online_audit.json").read_text(encoding="utf-8"))
    online = json.loads((OUT_DIR / "online_validation.json").read_text(encoding="utf-8"))
    experiments = json.loads((OUT_DIR / "mlp_experiments_v2.json").read_text(encoding="utf-8"))
    quality = json.loads((OUT_DIR / "data_quality" / "data_quality.json").read_text(encoding="utf-8"))
    dynamics = json.loads((OUT_DIR / "business_dynamics.json").read_text(encoding="utf-8"))
    ncf = json.loads((RESULTS_DIR / "ncf_metrics.json").read_text(encoding="utf-8"))

    # 1. V1 与 V2 章节完成率分布对比
    histogram = quality["distribution"]["chapter_ratio_histogram"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    width = 0.27
    positions = np.arange(10)
    for offset, (name, label, color) in enumerate((("v1", "V1 训练数据", COLORS[3]),
                                                  ("v2", "V2 合成数据", COLORS[0]),
                                                  ("business", "当前业务库", COLORS[2]))):
        ax.bar(positions + (offset - 1) * width, histogram[name]["share"], width=width, label=label,
               color=color)
    ax.set_xticks(positions, ["%.1f-%.1f" % (i / 10, (i + 1) / 10) for i in range(10)])
    ax.set_xlabel("章节完成率区间")
    ax.set_ylabel("样本占比")
    ax.set_title("图1  章节完成率分布：V1 / V2 / 业务库")
    ax.legend()
    (DATA_DIR / "fig01_chapter_ratio.json").write_text(json.dumps(histogram, ensure_ascii=False, indent=2),
                                                       encoding="utf-8")
    save(fig, "fig01_chapter_ratio_v1_vs_v2")

    # 2. V2 与业务输入六维特征分布对比（均值 ± 标准差，各自归一化到自身范围）
    features = list(quality["distribution"]["v2"].keys())
    fig, axes = plt.subplots(2, 3, figsize=(11, 6))
    for index, (name, axis) in enumerate(zip(features, axes.flat)):
        v2_stats = quality["distribution"]["v2"][name]
        business_stats = quality["distribution"]["business"][name]
        axis.boxplot([], positions=[0])
        for position, stats, label, color in ((0, v2_stats, "V2", COLORS[0]),
                                           (1, business_stats, "业务库", COLORS[2])):
            axis.errorbar(position, stats["mean"], yerr=stats["std"], fmt="o", color=color,
                          capsize=6, label=label)
            axis.plot([position - 0.15, position + 0.15], [stats["median"]] * 2, color=color, lw=2)
        axis.set_xticks([0, 1], ["V2", "业务库"])
        axis.set_title(name, fontsize=9)
    fig.suptitle("图2  六维特征分布：V2 合成数据与业务库（均值±标准差，横线为中位数）")
    fig.tight_layout()
    save(fig, "fig02_feature_distribution")

    # 3. 四个成绩等级样本分布
    fig, ax = plt.subplots(figsize=(6.5, 4))
    counts = [quality["distribution"]["v2_level_counts"].get(str(i), 0) for i in range(4)]
    ax.bar(LEVELS, counts, color=COLORS[:4])
    for i, value in enumerate(counts):
        ax.text(i, value, str(value), ha="center", va="bottom", fontsize=9)
    ax.set_ylabel("样本数")
    ax.set_title("图3  V2 数据集四个成绩等级样本分布")
    save(fig, "fig03_level_distribution")

    # 4. MLP 结构图
    fig, ax = plt.subplots(figsize=(8, 4))
    sizes = [6, 64, 32, 4]
    names = ["输入层\n6 维特征", "隐藏层 1\n64 (ReLU, Dropout 0.2)", "隐藏层 2\n32 (ReLU, Dropout 0.2)",
             "输出层\n4 类 (Softmax)"]
    for layer, (size, name) in enumerate(zip(sizes, names)):
        shown = min(size, 10)
        ys = np.linspace(0.5 - 0.35 * shown / 10, 0.5 + 0.35 * shown / 10, shown)
        ax.scatter([layer] * shown, ys, s=120, color=COLORS[layer % len(COLORS)], zorder=3)
        ax.text(layer, -0.05, name, ha="center", fontsize=8)
        if layer < 3:
            next_shown = min(sizes[layer + 1], 10)
            next_ys = np.linspace(0.5 - 0.35 * next_shown / 10, 0.5 + 0.35 * next_shown / 10, next_shown)
            for y1 in ys[::2]:
                for y2 in next_ys[::2]:
                    ax.plot([layer, layer + 1], [y1, y2], color="gray", alpha=0.12, lw=0.5)
    ax.set_xlim(-0.5, 3.5)
    ax.set_ylim(-0.15, 1.0)
    ax.axis("off")
    ax.set_title("图4  最终成绩预测 MLP 结构（phase03c-v2，2 660 参数）")
    save(fig, "fig04_mlp_structure")

    # 5. 训练 / 验证损失曲线（部署模型 D2）
    history = experiments["experiments"]["D2"]["history"]
    fig, ax = plt.subplots(figsize=(7, 4))
    epochs = [row["epoch"] for row in history]
    ax.plot(epochs, [row["train_loss"] for row in history], color=COLORS[0], label="训练损失")
    ax.plot(epochs, [row["val_loss"] for row in history], color=COLORS[3], label="验证损失")
    best = experiments["experiments"]["D2"]["best_epoch"]
    ax.axvline(best, color="gray", ls="--", lw=1, label="最佳 epoch (%d)" % best)
    ax.set_xlabel("epoch")
    ax.set_ylabel("交叉熵损失")
    ax.set_title("图5  D2 训练/验证损失曲线")
    ax.legend()
    save(fig, "fig05_training_curve")

    # 6. 不同分类算法性能对比（测试集）
    names = ["多数类", "逻辑回归", "随机森林", "MLP-D1", "MLP-D2", "MLP-D3"]
    keys = [("B0_Majority", experiments["baselines"]["test"]["B0_Majority"]),
            ("B1_LogReg", experiments["baselines"]["test"]["B1_LogisticRegression"]),
            ("B2_RF", experiments["baselines"]["test"]["B2_RandomForest"]),
            ("D1", experiments["experiments"]["D1"]["test"]),
            ("D2", experiments["experiments"]["D2"]["test"]),
            ("D3", experiments["experiments"]["D3"]["test"])]
    metric_names = ["accuracy", "macro_f1", "weighted_f1"]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    positions = np.arange(len(names))
    for offset, metric in enumerate(metric_names):
        values = [entry[1][metric] for entry in keys]
        ax.bar(positions + (offset - 1) * 0.27, values, 0.27, label=metric, color=COLORS[offset])
    ax.set_xticks(positions, names)
    ax.set_ylim(0, 1)
    ax.set_ylabel("指标")
    ax.set_title("图6  分类算法性能对比（V2 测试集，60% 截点）")
    ax.legend()
    save(fig, "fig06_algorithm_comparison")

    # 7. 混淆矩阵（部署模型，测试集）
    matrix = np.array(experiments["experiments"]["D2"]["test"]["confusion_matrix"])
    fig, ax = plt.subplots(figsize=(5.5, 4.5))
    image = ax.imshow(matrix, cmap="Blues")
    for i in range(4):
        for j in range(4):
            ax.text(j, i, matrix[i, j], ha="center", va="center",
                    color="white" if matrix[i, j] > matrix.max() / 2 else "black", fontsize=9)
    ax.set_xticks(range(4), LEVELS)
    ax.set_yticks(range(4), LEVELS)
    ax.set_xlabel("预测")
    ax.set_ylabel("真实")
    ax.set_title("图7  D2 混淆矩阵（V2 测试集）")
    fig.colorbar(image, ax=ax, shrink=0.8)
    save(fig, "fig07_confusion_matrix")

    # 8. 各等级 Precision / Recall / F1
    per_class = experiments["experiments"]["D2"]["test"]["per_class"]
    fig, ax = plt.subplots(figsize=(7, 4))
    positions = np.arange(4)
    for offset, metric in enumerate(("precision", "recall", "f1")):
        ax.bar(positions + (offset - 1) * 0.27, [per_class[l][metric] for l in LEVELS], 0.27,
               label=metric, color=COLORS[offset])
    ax.set_xticks(positions, LEVELS)
    ax.set_ylim(0, 1)
    ax.set_title("图8  各等级 Precision / Recall / F1（D2 测试集）")
    ax.legend()
    save(fig, "fig08_per_class_metrics")

    # 9. 校准可靠性曲线
    curve = experiments["reliability_curve"]["before"]
    fig, ax = plt.subplots(figsize=(5.5, 5))
    points = [(c["confidence"], c["accuracy"], c["count"]) for c in curve if c["count"]]
    ax.plot([0, 1], [0, 1], ls="--", color="gray", label="完美校准")
    ax.plot([p[0] for p in points], [p[1] for p in points], "o-", color=COLORS[0], label="phase03c-v2")
    ax.set_xlabel("平均置信度")
    ax.set_ylabel("实际准确率")
    ax.set_title("图9  可靠性曲线（验证集，T = %.2f）" % experiments["calibration"]["temperature"])
    ax.legend()
    save(fig, "fig09_reliability_curve")

    # 10. 线上模型更新前后预测分布对比
    fig, ax = plt.subplots(figsize=(7, 4))
    positions = np.arange(4)
    before = [online["phase03b"]["level_counts"][l] for l in LEVELS]
    after = [online["phase03c"]["level_counts"][l] for l in LEVELS]
    ax.bar(positions - 0.2, before, 0.4, label="Phase 03B (phase03b-v1)", color=COLORS[3])
    ax.bar(positions + 0.2, after, 0.4, label="Phase 03C (phase03c-v2)", color=COLORS[0])
    ax.set_xticks(positions, LEVELS)
    ax.set_ylabel("预测数量")
    ax.set_title("图10  线上预测分布对比（业务库快照，89 条有效预测）")
    ax.legend()
    save(fig, "fig10_online_before_after")

    # 11. 典型学生的学习行为与预测概率变化
    timeline = dynamics["timeline"]
    steps = [row["step"] for row in timeline]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    for level_index, level in enumerate(LEVELS):
        values = [(row["probabilities"] or {}).get(level) for row in timeline]
        values = [np.nan if v is None else v for v in values]
        ax.plot(range(len(steps)), values, "o-", label=level, color=COLORS[level_index])
    ax.set_xticks(range(len(steps)), steps, rotation=20, fontsize=7)
    ax.set_ylabel("预测概率")
    ax.set_title("图11  学习行为变化过程中的预测概率（业务库临时副本）")
    ax.legend(ncol=4)
    save(fig, "fig11_business_dynamics")

    # 12. NeuFM 结构图
    fig, ax = plt.subplots(figsize=(9, 4.5))
    boxes = {
        "用户 ID": (0.03, 0.72), "课程 ID": (0.03, 0.45), "14 维行为特征": (0.03, 0.18),
        "GMF 用户嵌入 (16)": (0.28, 0.80), "GMF 课程嵌入 (16)": (0.28, 0.60),
        "MLP 用户嵌入 (32)": (0.28, 0.40), "MLP 课程嵌入 (32)": (0.28, 0.22),
        "MLP 128-64-32": (0.52, 0.30), "GMF 元素积 (16)": (0.52, 0.70),
        "融合层 Linear(48,1)": (0.74, 0.50), "Sigmoid 评分": (0.90, 0.50),
    }
    for label, (x, y) in boxes.items():
        ax.add_patch(plt.Rectangle((x - 0.09, y - 0.06), 0.18, 0.12, fill=False, ec=COLORS[0], lw=1.2))
        ax.text(x, y, label, ha="center", va="center", fontsize=7.5)
    edges = [("用户 ID", "GMF 用户嵌入 (16)"), ("课程 ID", "GMF 课程嵌入 (16)"),
             ("GMF 用户嵌入 (16)", "GMF 元素积 (16)"), ("GMF 课程嵌入 (16)", "GMF 元素积 (16)"),
             ("GMF 元素积 (16)", "融合层 Linear(48,1)"), ("用户 ID", "MLP 用户嵌入 (32)"),
             ("课程 ID", "MLP 课程嵌入 (32)"), ("MLP 用户嵌入 (32)", "MLP 128-64-32"),
             ("MLP 课程嵌入 (32)", "MLP 128-64-32"), ("14 维行为特征", "MLP 128-64-32"),
             ("MLP 128-64-32", "融合层 Linear(48,1)"), ("融合层 Linear(48,1)", "Sigmoid 评分")]
    for start, end in edges:
        x1, y1 = boxes[start]
        x2, y2 = boxes[end]
        ax.annotate("", xy=(x2 - 0.09 if x2 > x1 else x2 + 0.09, y2), xytext=(x1 + 0.09 if x2 > x1 else x1 - 0.09, y1),
                    arrowprops={"arrowstyle": "->", "color": "gray", "lw": 0.8})
    ax.set_xlim(0, 1)
    ax.set_ylim(0.05, 0.95)
    ax.axis("off")
    ax.set_title("图12  NeuMF 推荐模型结构（phase03a-v1，119 377 参数）")
    save(fig, "fig12_neumf_structure")

    # 13. NeuMF 推荐指标对比
    neumf_metrics = ncf["test"]
    popularity = ncf["baselines"]["Popularity"]
    metric_keys = ["Recall@5", "Recall@10", "NDCG@5", "NDCG@10"]
    fig, ax = plt.subplots(figsize=(7, 4))
    positions = np.arange(len(metric_keys))
    ax.bar(positions - 0.2, [popularity[k] for k in metric_keys], 0.4, label="Popularity", color=COLORS[2])
    ax.bar(positions + 0.2, [neumf_metrics[k] for k in metric_keys], 0.4, label="NeuMF", color=COLORS[0])
    for index, key in enumerate(metric_keys):
        ax.text(index - 0.2, popularity[key], "%.4f" % popularity[key], ha="center", va="bottom", fontsize=7)
        ax.text(index + 0.2, neumf_metrics[key], "%.4f" % neumf_metrics[key], ha="center", va="bottom", fontsize=7)
    ax.set_xticks(positions, metric_keys)
    ax.set_title("图13  NeuMF 与 Popularity 推荐指标对比（测试集，完整候选集）")
    ax.legend()
    save(fig, "fig13_ncf_metrics")

    print("figures:", sorted(p.name for p in FIG_DIR.glob("*.png")))


if __name__ == "__main__":
    main()
