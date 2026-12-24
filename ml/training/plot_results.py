"""生成精简的科研风格图表（白色背景、统一字体、300dpi）。"""

import csv
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from ml.config import FIGURES_DIR, RESULTS_DIR

plt.rcParams.update({
    "figure.facecolor": "white", "axes.facecolor": "white", "font.size": 10,
    "axes.grid": True, "grid.alpha": 0.3, "axes.spines.top": False, "axes.spines.right": False,
})


def _read_history(name: str):
    with open(RESULTS_DIR / name, encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return {key: [float(r[key]) for r in rows] for key in rows[0]}


def plot_loss(history_file: str, output: str, title: str) -> None:
    history = _read_history(history_file)
    fig, ax = plt.subplots(figsize=(6, 3.6))
    ax.plot(history["epoch"], history["train_loss"], marker="o", label="train loss")
    val_key = "validation_loss" if "validation_loss" in history else "val_loss"
    ax.plot(history["epoch"], history[val_key], marker="s", label="validation loss")
    ax.set_xlabel("Epoch")
    ax.set_ylabel("Loss")
    ax.set_title(title)
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / output, dpi=300)
    plt.close(fig)


def plot_ncf_baseline() -> None:
    metrics = json.loads((RESULTS_DIR / "ncf_metrics.json").read_text(encoding="utf-8"))
    test, popularity = metrics["test"], metrics["baselines"]["Popularity"]
    keys = ["Recall@5", "Recall@10", "NDCG@5", "NDCG@10"]
    x = np.arange(len(keys))
    fig, ax = plt.subplots(figsize=(6, 3.6))
    ax.bar(x - 0.18, [popularity[k] for k in keys], 0.36, label="Popularity")
    ax.bar(x + 0.18, [test[k] for k in keys], 0.36, label="NeuMF")
    ax.set_xticks(x, keys)
    ax.set_ylabel("Score")
    ax.set_title("NCF: test set vs Popularity baseline")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "ncf_baseline_comparison.png", dpi=300)
    plt.close(fig)


def plot_mlp_baseline() -> None:
    metrics = json.loads((RESULTS_DIR / "mlp_metrics.json").read_text(encoding="utf-8"))
    methods = ["MajorityClass", "LogisticRegression", "MLP"]
    keys = ["accuracy", "macro_f1", "weighted_f1"]
    labels = ["Accuracy", "Macro-F1", "Weighted-F1"]
    x = np.arange(len(keys))
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    for offset, method in zip((-0.26, 0, 0.26), methods):
        values = [metrics["baselines"][method][k] for k in keys]
        ax.bar(x + offset, values, 0.24, label=method)
    ax.set_xticks(x, labels)
    ax.set_ylabel("Score")
    ax.set_title("M5: test set baseline comparison")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "mlp_baseline_comparison.png", dpi=300)
    plt.close(fig)


def plot_confusion() -> None:
    metrics = json.loads((RESULTS_DIR / "mlp_metrics.json").read_text(encoding="utf-8"))
    matrix = np.array(metrics["test"]["confusion_matrix"])
    fig, ax = plt.subplots(figsize=(4.2, 3.6))
    image = ax.imshow(matrix, cmap="Blues")
    fig.colorbar(image, ax=ax, fraction=0.046)
    names = ["Poor", "Medium", "Good", "Excellent"]
    ax.set_xticks(range(4), names)
    ax.set_yticks(range(4), names)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")
    ax.set_title("M5 MLP confusion matrix (test)")
    ax.grid(False)
    for i in range(4):
        for j in range(4):
            ax.text(j, i, int(matrix[i, j]), ha="center", va="center",
                    color="white" if matrix[i, j] > matrix.max() / 2 else "black")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "mlp_confusion_matrix.png", dpi=300)
    plt.close(fig)


def main() -> None:
    plot_loss("ncf_history.csv", "ncf_training_loss.png", "NeuMF training curve")
    plot_loss("mlp_history.csv", "mlp_training_loss.png", "Score MLP training curve")
    plot_ncf_baseline()
    plot_mlp_baseline()
    plot_confusion()
    print("figures written to", FIGURES_DIR)


if __name__ == "__main__":
    main()
