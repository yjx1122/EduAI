# -*- coding: utf-8 -*-
"""把 Phase 03C 的原始结果文件整理成报告用的 CSV。

数据源（只读）：
- ml/results/phase03c/mlp_experiments_v2.json
- ml/results/phase03c/recommendation_validation.json
- ml/results/phase03c/online_validation.json
- ml/results/phase03c/data_quality/data_quality.json

输出：algorithm_comparison.csv / per_class_metrics.csv / confusion_matrix.csv /
training_history_D2.csv / multi_seed.csv / cutoff_robustness.csv / confirmation_set.csv /
neumf_metrics.csv / online_before_after.csv
"""

import csv
import json
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[3]
RESULTS = PROJECT / "ml" / "results" / "phase03c"
OUT = Path(__file__).resolve().parent


def write(name, header, rows):
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)
    print("wrote", name, len(rows), "rows")


def main():
    mlp = json.loads((RESULTS / "mlp_experiments_v2.json").read_text(encoding="utf-8"))
    rec = json.loads((RESULTS / "recommendation_validation.json").read_text(encoding="utf-8"))
    online = json.loads((RESULTS / "online_validation.json").read_text(encoding="utf-8"))
    quality = json.loads((RESULTS / "data_quality" / "data_quality.json").read_text(encoding="utf-8"))

    # 1. 算法对比（测试集）
    rows = []
    names = {"B0_Majority": "B0 多数类", "B1_LogisticRegression": "B1 逻辑回归",
             "B2_RandomForest": "B2 随机森林"}
    for key, item in mlp["baselines"]["test"].items():
        rows.append([names.get(key, key), item["accuracy"], item["macro_f1"], item["weighted_f1"],
                     "", "", ""])
    for key, item in mlp["experiments"].items():
        test = item["test"]
        rows.append(["%s%s" % (key, "（部署）" if key == "D2" else ""), test["accuracy"],
                     test["macro_f1"], test["weighted_f1"], test["balanced_accuracy"],
                     test["ece"], test["nll"]])
    write("algorithm_comparison.csv",
          ["model", "accuracy", "macro_f1", "weighted_f1", "balanced_accuracy", "ece", "nll"], rows)

    # 2. 混淆矩阵与每类指标（D2 测试集）
    d2 = mlp["experiments"]["D2"]["test"]
    write("confusion_matrix.csv", ["真实\\预测", "差", "中", "良", "优"],
          [[label] + row for label, row in zip(["差", "中", "良", "优"], d2["confusion_matrix"])])
    write("per_class_metrics.csv", ["类别", "precision", "recall", "f1", "support"],
          [[name, m["precision"], m["recall"], m["f1"], m["support"]]
           for name, m in d2["per_class"].items()])

    # 3. 训练历史（D2，真实逐 epoch 记录）
    history = mlp["experiments"]["D2"]["history"]
    write("training_history_D2.csv", list(history[0].keys()), [list(h.values()) for h in history])

    # 4. 多随机种子
    seed_rows = []
    for seed, item in mlp["multi_seed"]["results"].items():
        for split in ("val", "test"):
            metrics = item.get(split)
            if metrics is None:
                continue
            seed_rows.append([seed, split, metrics["accuracy"], metrics["macro_f1"],
                              metrics["weighted_f1"]])
    write("multi_seed.csv", ["seed", "split", "accuracy", "macro_f1", "weighted_f1"], seed_rows)
    write("multi_seed_summary.csv", ["metric", "mean", "std"],
          [[k, v["mean"], v["std"]] for k, v in mlp["multi_seed"]["summary"].items()])

    # 5. 分截点稳定性
    write("cutoff_robustness.csv", ["cutoff", "n", "accuracy", "macro_f1", "weighted_f1", "nll", "ece"],
          [[cutoff, item["n"], item["selected_model"]["accuracy"], item["selected_model"]["macro_f1"],
            item["selected_model"]["weighted_f1"], item["selected_model"]["nll"],
            item["selected_model"]["ece"]]
           for cutoff, item in mlp["cutoff_robustness"].items()])

    # 6. 确认集
    confirm_rows = []
    for key, item in mlp["baselines"]["confirmation"].items():
        confirm_rows.append([names.get(key, key), item["accuracy"], item["macro_f1"], item["weighted_f1"]])
    for key, item in mlp["experiments"].items():
        c = item["confirmation"]
        confirm_rows.append([key, c["accuracy"], c["macro_f1"], c["weighted_f1"]])
    write("confirmation_set.csv", ["model", "accuracy", "macro_f1", "weighted_f1"], confirm_rows)

    # 7. NeuMF 指标
    print("recommendation_validation keys:", list(rec.keys()))
    (OUT / "recommendation_validation.json").write_text(
        json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")

    # 8. 在线预测前后对比
    before, after = online["phase03b"], online["phase03c"]
    write("online_before_after.csv",
          ["指标", "Phase 03B", "Phase 03C"],
          [["样本数", before["n"], after["n"]],
           ["覆盖率", before["coverage"], after["coverage"]],
           ["差 / 中 / 良 / 优",
            "%d/%d/%d/%d" % tuple(before["level_counts"][k] for k in ("差", "中", "良", "优")),
            "%d/%d/%d/%d" % tuple(after["level_counts"][k] for k in ("差", "中", "良", "优"))],
           ["平均置信度", before["mean_confidence"], after["mean_confidence"]],
           ["中位置信度", before["median_confidence"], after["median_confidence"]],
           ["P95 置信度", before["p95_confidence"], after["p95_confidence"]],
           ["置信度 > 0.99 占比", before["share_gt_0_99"], after["share_gt_0_99"]],
           ["平均熵", before["mean_entropy"], after["mean_entropy"]],
           ["最大 |z|", before["max_abs_scaled"], after["max_abs_scaled"]]])

    write("data_quality_integrity.csv", ["项目", "值"],
          [[k, v] for k, v in quality["integrity"].items()])


if __name__ == "__main__":
    main()
