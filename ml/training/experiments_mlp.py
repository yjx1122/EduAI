"""M5 成绩预测 MLP 的轻量对照实验 E0-E3（Phase 03B）。

固定：seed=3407、原有模拟数据与学生分组划分、训练集拟合的标准化参数。
模型与最佳 epoch 只依据验证集综合分选择：

    S = 0.40 * Macro-F1 + 0.30 * Accuracy + 0.30 * Weighted-F1

数据来源局限：模拟数据中章节完成率几乎恒为 0，在线真实完成率远高于训练分布，
导致置信度饱和。本轮不修改模拟数据的生成公式，只如实记录该局限。

独立确认集：使用另一个随机种子重新生成模拟学生（ID 命名空间隔离），
不参与训练、预处理拟合与超参数选择；锁定最终候选模型后才评估。
"""

import json
import time
from typing import Dict

import numpy as np
import torch
from torch import nn

from ml.config import (
    ARTIFACTS_DIR, PROCESSED_DIR, RESULTS_DIR, SEED, SYNTHETIC_USER_ID_BASE,
    set_seed, select_device,
)
from ml.data.feature_engineering import fit_preprocessor, group_split_by_student, transform
from ml.models.score_mlp import ScoreMLP
from ml.training.baselines import logistic_regression_baseline, majority_baseline
from ml.training.evaluate import classification_metrics

OUT_DIR = RESULTS_DIR / "phase03b"
CONFIRM_SEED = 20261218

EXPERIMENTS = {
    # E0：复现 Phase 03A（Adam、逆频率类别权重、验证 Macro-F1 选模）
    "E0": {"hidden": (64, 32), "dropout": 0.2, "weight": "inverse_frequency", "lr": 1e-3,
           "weight_decay": 1e-3, "optimizer": "Adam", "max_epochs": 50, "patience": 5, "seed": SEED},
    "E1": {"hidden": (64, 32), "dropout": 0.2, "weight": None, "lr": 1e-3,
           "weight_decay": 1e-4, "optimizer": "AdamW", "max_epochs": 100, "patience": 12, "seed": SEED},
    "E2": {"hidden": (64, 32), "dropout": 0.2, "weight": "sqrt_inverse", "lr": 1e-3,
           "weight_decay": 1e-4, "optimizer": "AdamW", "max_epochs": 100, "patience": 12, "seed": SEED},
    "E3": {"hidden": (32, 16), "dropout": 0.1, "weight": None, "lr": 1e-3,
           "weight_decay": 1e-4, "optimizer": "AdamW", "max_epochs": 100, "patience": 12, "seed": SEED},
}


def composite_score(metrics: Dict) -> float:
    return round(0.40 * metrics["macro_f1"] + 0.30 * metrics["accuracy"]
                 + 0.30 * metrics["weighted_f1"], 4)


def class_weights(kind: str, y_train: np.ndarray, n_classes: int = 4) -> torch.Tensor:
    counts = np.bincount(y_train, minlength=n_classes).astype(np.float64)
    if kind == "inverse_frequency":
        weights = counts.sum() / (counts * n_classes)
    elif kind == "sqrt_inverse":
        weights = np.sqrt(counts.sum() / (n_classes * counts))
    else:
        return None
    weights = weights / weights.mean()
    return torch.tensor(weights, dtype=torch.float32)


def train_one(name: str, config: Dict, X_scaled: np.ndarray, y: np.ndarray,
              split: Dict, device: torch.device) -> Dict:
    set_seed(config["seed"])
    train_idx, val_idx = split["train"], split["val"]
    X_train = torch.tensor(X_scaled[train_idx], dtype=torch.float32)
    y_train = torch.tensor(y[train_idx], dtype=torch.long)
    X_val = torch.tensor(X_scaled[val_idx], dtype=torch.float32).to(device)
    y_val = y[val_idx]
    y_val_tensor = torch.tensor(y_val).to(device)

    model = ScoreMLP(6, config["hidden"], 4, config["dropout"]).to(device)
    optimizer = (torch.optim.AdamW if config["optimizer"] == "AdamW" else torch.optim.Adam)(
        model.parameters(), lr=config["lr"], weight_decay=config["weight_decay"])
    weight = class_weights(config["weight"], y[train_idx])
    criterion = nn.CrossEntropyLoss(weight=None if weight is None else weight.to(device))

    generator = torch.Generator().manual_seed(config["seed"])
    best_state, best_score, best_epoch, wait, best_metrics = None, -1.0, 0, 0, None
    history = []
    started = time.time()
    n = X_train.shape[0]
    for epoch in range(1, config["max_epochs"] + 1):
        model.train()
        permutation = torch.randperm(n, generator=generator)
        total_loss = 0.0
        for start in range(0, n, 128):
            batch = permutation[start:start + 128]
            optimizer.zero_grad()
            loss = criterion(model(X_train[batch].to(device)), y_train[batch].to(device))
            loss.backward()
            optimizer.step()
            total_loss += float(loss.item()) * batch.shape[0]
        model.eval()
        with torch.inference_mode():
            val_logits = model(X_val)
            val_loss = float(criterion(val_logits, y_val_tensor).item())
            val_pred = val_logits.argmax(dim=1).cpu().numpy()
        metrics = classification_metrics(y_val, val_pred)
        score = composite_score(metrics)
        history.append({"epoch": epoch, "train_loss": round(total_loss / n, 4),
                        "val_loss": round(val_loss, 4), "val_accuracy": metrics["accuracy"],
                        "val_macro_f1": metrics["macro_f1"], "val_weighted_f1": metrics["weighted_f1"],
                        "val_composite": score})
        if score > best_score:
            best_score, best_epoch, wait = score, epoch, 0
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
            best_metrics = metrics
        else:
            wait += 1
            if wait >= config["patience"]:
                break
    model.load_state_dict(best_state)
    model.eval()
    return {"name": name, "model": model, "history": history, "best_epoch": best_epoch,
            "val_metrics": best_metrics, "val_composite": best_score,
            "training_seconds": round(time.time() - started, 2),
            "parameters": sum(p.numel() for p in model.parameters()),
            "config": {k: (list(v) if isinstance(v, tuple) else v) for k, v in config.items()}}


def evaluate_on(model: ScoreMLP, X: np.ndarray, y: np.ndarray, device: torch.device) -> Dict:
    model.eval()
    with torch.inference_mode():
        probabilities = torch.softmax(model(torch.tensor(X, dtype=torch.float32).to(device)), dim=-1)
        prediction = probabilities.argmax(dim=1).cpu().numpy()
    metrics = classification_metrics(y, prediction)
    metrics["balanced_accuracy"] = round(float(np.mean([
        metrics["confusion_matrix"][c][c] / max(1, sum(metrics["confusion_matrix"][c]))
        for c in range(4)])), 4)
    metrics["mean_confidence"] = round(float(probabilities.max(dim=1).values.mean()), 4)
    return metrics


def build_confirmation_set() -> Dict:
    """用不同随机种子重新生成模拟学生，ID 与训练空间完全隔离。"""
    from ml.data.generate_demo_data import read_business_ids, generate
    from ml.training.train_mlp import load_mlp_dataset
    from ml.config import BUSINESS_DB, N_CATEGORIES

    dataset = load_mlp_dataset()
    training_students = set(int(s) for s in np.load(PROCESSED_DIR / "mlp_dataset.npz")["student_ids"])
    rng = np.random.default_rng(CONFIRM_SEED)
    business = read_business_ids(BUSINESS_DB)
    raw = generate(rng, business)

    # 确认集学生使用独立 ID 段，确保与训练/验证/测试学生不重叠。
    offset = SYNTHETIC_USER_ID_BASE + 500000
    remap = {}
    for student in raw["students"]:
        remap[student["student_id"]] = student["student_id"] + offset
        student["student_id"] += offset
    for key in ("interactions", "logs", "assignments", "submissions", "outcomes"):
        for row in raw[key]:
            row["student_id"] = remap[row["student_id"]]

    logs_by_course, assignments_by_course, submissions_by_course = {}, {}, {}
    for log in raw["logs"]:
        logs_by_course.setdefault((log["student_id"], log["course_id"]), []).append(log)
    for a in raw["assignments"]:
        assignments_by_course.setdefault((a["student_id"], a["course_id"]), []).append(a)
    for s in raw["submissions"]:
        submissions_by_course.setdefault((s["student_id"], s["course_id"]), []).append(s)
    chapter_count = {c["course_id"]: c["chapter_count"] for c in raw["courses"]}

    from ml.data.feature_engineering import FEATURE_NAMES, six_dim_features

    rows, labels, students = [], [], []
    for outcome in raw["outcomes"]:
        key = (outcome["student_id"], outcome["course_id"])
        features = six_dim_features(logs_by_course.get(key, []), chapter_count[outcome["course_id"]],
                                    assignments_by_course.get(key, []), submissions_by_course.get(key, []),
                                    outcome["cutoff_day"])
        rows.append([np.nan if features[n] is None else features[n] for n in FEATURE_NAMES])
        labels.append(outcome["level"])
        students.append(outcome["student_id"])
    X = np.asarray(rows, dtype=np.float64)
    assert not set(students) & training_students, "确认集学生必须与训练学生完全隔离"
    import hashlib

    fingerprint = hashlib.sha256(np.nan_to_num(X).tobytes()).hexdigest()[:16]
    return {"X": X, "y": np.asarray(labels, dtype=np.int64), "students": students,
            "fingerprint": fingerprint, "n_samples": len(labels)}


def promote_selected(result: Dict) -> Dict:
    """把选中的实验模型写入在线推理产物（结构与标准化参数保持不变）。

    更新前保留旧权重到 ml/results/phase03b/，并同步 model_config.json 中的 MLP 配置，
    确保权重、结构、特征定义、标准化参数完全配套。
    """
    import shutil

    config = result["config"]
    weight_path = ARTIFACTS_DIR / "mlp_best.pth"
    if weight_path.exists():
        shutil.copy2(weight_path, OUT_DIR / "mlp_best_phase03a_backup.pth")
    torch.save(result["model"].state_dict(), weight_path)
    config_path = ARTIFACTS_DIR / "model_config.json"
    merged = json.loads(config_path.read_text(encoding="utf-8"))
    merged["mlp"].update({
        "version": "phase03b-v1",
        "hidden_dims": list(config["hidden"]),
        "dropout": config["dropout"],
        "class_weight": config["weight"],
        "optimizer": config["optimizer"],
        "learning_rate": config["lr"],
        "weight_decay": config["weight_decay"],
        "best_epoch": result["best_epoch"],
        "parameters": result["parameters"],
    })
    config_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"promoted": result["name"], "version": "phase03b-v1",
            "weights": str(weight_path), "backup": "ml/results/phase03b/mlp_best_phase03a_backup.pth"}


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    device = select_device()
    from ml.training.train_mlp import load_mlp_dataset

    dataset = load_mlp_dataset()
    preprocessor = dataset["meta"]["preprocessor"]
    X_scaled = transform(dataset["X"], preprocessor)
    y = dataset["y"]
    split = {"train": dataset["train"], "val": dataset["val"], "test": dataset["test"]}

    confirmation = build_confirmation_set()
    (OUT_DIR / "confirmation_set_manifest.json").write_text(json.dumps({
        "seed": CONFIRM_SEED, "fingerprint": confirmation["fingerprint"],
        "n_samples": confirmation["n_samples"],
        "note": "确认集在训练前固定生成；不参与训练、预处理拟合与超参数选择。",
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    results = {}
    for name, config in EXPERIMENTS.items():
        result = train_one(name, config, X_scaled, y, split, device)
        result["test_metrics"] = evaluate_on(result["model"], X_scaled[split["test"]], y[split["test"]], device)
        results[name] = result
        print(name, "val S=%.4f" % result["val_composite"], "test", {
            k: result["test_metrics"][k] for k in ("accuracy", "macro_f1", "weighted_f1")})

    # 基线（相同划分、相同输入特征）
    X_train, X_test = X_scaled[split["train"]], X_scaled[split["test"]]
    y_train, y_test = y[split["train"]], y[split["test"]]
    baselines = {
        "MajorityClass": majority_baseline(y_train, y_test),
        "LogisticRegression": logistic_regression_baseline(X_train, y_train, X_test, y_test),
    }
    for name, metrics in baselines.items():
        metrics["balanced_accuracy"] = round(float(np.mean([
            metrics["confusion_matrix"][c][c] / max(1, sum(metrics["confusion_matrix"][c]))
            for c in range(4)])), 4)

    # 模型选择规则在实验前固定：验证集综合分最高者。
    selected = max(results.values(), key=lambda r: r["val_composite"])["name"]

    # 锁定候选后才在新确认集上评估；预处理参数仍来自原训练集。
    X_confirm = transform(confirmation["X"], preprocessor)
    confirmation_metrics = {
        name: evaluate_on(result["model"], X_confirm, confirmation["y"], device)
        for name, result in results.items()
    }
    from sklearn.linear_model import LogisticRegression

    lr = LogisticRegression(max_iter=2000, random_state=SEED).fit(X_train, y_train)
    lr_pred = lr.predict(X_confirm)
    confirmation_metrics["LogisticRegression"] = classification_metrics(confirmation["y"], lr_pred)
    confirmation_metrics["MajorityClass"] = classification_metrics(
        confirmation["y"], np.full_like(confirmation["y"], int(np.bincount(y_train).argmax())))

    # 只有确认集上确实更好时才更新在线模型（否则保留原模型）。
    promotion = None
    old = confirmation_metrics.get("E0")
    new = confirmation_metrics[selected]
    if old is not None and new["macro_f1"] > old["macro_f1"] and new["weighted_f1"] >= old["weighted_f1"]:
        promotion = promote_selected(results[selected])

    # 与 Phase 03A 原测试指标对比。
    phase03a = json.loads((ARTIFACTS_DIR.parent / "baselines" / "phase03a" / "results" / "mlp_metrics.json")
                          .read_text(encoding="utf-8"))

    phase03a_metrics = {
        "test": {k: phase03a["test"][k] for k in ("accuracy", "macro_f1", "weighted_f1",
                                                 "per_class_f1", "confusion_matrix")},
        "baselines": {k: {m: v[m] for m in ("accuracy", "macro_f1", "weighted_f1")}
                      for k, v in phase03a["baselines"].items()},
    }

    payload = {
        "selection_rule": "S = 0.40*MacroF1 + 0.30*Accuracy + 0.30*WeightedF1 (validation only)",
        "selected_experiment": selected,
        "device": str(device),
        "experiments": {
            name: {
                "config": result["config"], "parameters": result["parameters"],
                "best_epoch": result["best_epoch"], "training_seconds": result["training_seconds"],
                "val_metrics": result["val_metrics"], "val_composite": result["val_composite"],
                "test_metrics": result["test_metrics"],
                "confirmation_metrics": confirmation_metrics[name],
                "history": result["history"],
            }
            for name, result in results.items()
        },
        "baselines_test": baselines,
        "confirmation_set": {
            "seed": CONFIRM_SEED, "fingerprint": confirmation["fingerprint"],
            "n_samples": confirmation["n_samples"],
            "class_counts": {int(k): int(v) for k, v in zip(*np.unique(confirmation["y"], return_counts=True))},
            "metrics": confirmation_metrics,
        },
        "phase03a": phase03a_metrics,
        "promotion": promotion,
    }
    (OUT_DIR / "mlp_experiments.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                                  encoding="utf-8")
    print("selected:", selected, "promotion:", promotion)
    print("confirmation metrics:", {k: {m: v[m] for m in ("accuracy", "macro_f1", "weighted_f1")}
                                     for k, v in confirmation_metrics.items()})


if __name__ == "__main__":
    main()
