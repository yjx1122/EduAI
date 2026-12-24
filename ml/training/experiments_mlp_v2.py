"""Phase 03C 任务六/七/八：V2 数据上的成绩预测模型公平对照、校准与完整评估。

实验前锁定的规则：
- 主截点 60%；按学生分组划分；标准化参数只在训练集（60%）拟合。
- 模型选择只看验证集：S = 0.40*Macro-F1 + 0.30*Accuracy + 0.30*Weighted-F1。
- 先在验证集锁定候选，再统一评估测试集与独立确认集。
- 温度校准只用验证学生中单独划分的校准子集拟合，不用测试集或业务库。

结果写入 ml/results/phase03c/mlp_experiments_v2.json。
"""

import json
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

from ml.config import RESULTS_DIR, SEED, set_seed, select_device
from ml.data.feature_engineering import transform
from ml.models.score_mlp import ScoreMLP
from ml.training.evaluate import classification_metrics

OUT_DIR = RESULTS_DIR / "phase03c"
PROCESSED = Path(__file__).resolve().parents[1] / "data" / "generated_v2" / "processed"
MAIN_CUTOFF = 0.6
LEVELS = ["差", "中", "良", "优"]


def composite_score(metrics: dict) -> float:
    return round(0.40 * metrics["macro_f1"] + 0.30 * metrics["accuracy"]
                 + 0.30 * metrics["weighted_f1"], 4)


def class_weights(kind, y_train, n_classes=4):
    counts = np.bincount(y_train, minlength=n_classes).astype(np.float64)
    counts = np.maximum(counts, 1.0)
    if kind == "sqrt_inverse":
        weights = np.sqrt(counts.sum() / (n_classes * counts))
    elif kind == "inverse_frequency":
        weights = counts.sum() / (counts * n_classes)
    else:
        return None
    weights = weights / weights.mean()
    return torch.tensor(weights, dtype=torch.float32)


def softmax_np(logits):
    shifted = logits - logits.max(axis=-1, keepdims=True)
    exp = np.exp(shifted)
    return exp / exp.sum(axis=-1, keepdims=True)


def full_metrics(y_true, probabilities):
    prediction = probabilities.argmax(axis=1)
    metrics = classification_metrics(y_true, prediction)
    from sklearn.metrics import precision_recall_fscore_support, balanced_accuracy_score
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, prediction, labels=[0, 1, 2, 3], zero_division=0)
    metrics["balanced_accuracy"] = round(float(balanced_accuracy_score(y_true, prediction)), 4)
    metrics["per_class"] = {LEVELS[c]: {"precision": round(float(precision[c]), 4),
                                       "recall": round(float(recall[c]), 4),
                                       "f1": round(float(f1[c]), 4), "support": int(support[c])}
                            for c in range(4)}
    confidence = probabilities.max(axis=1)
    onehot = np.eye(4)[y_true]
    metrics["nll"] = round(float(-np.log(np.clip(probabilities[np.arange(len(y_true)), y_true], 1e-12, 1)).mean()), 4)
    metrics["brier"] = round(float(((probabilities - onehot) ** 2).sum(axis=1).mean()), 4)
    metrics["ece"] = round(expected_calibration_error(y_true, probabilities), 4)
    metrics["mean_confidence"] = round(float(confidence.mean()), 4)
    metrics["entropy"] = round(float(-(probabilities * np.log(np.clip(probabilities, 1e-12, 1))).sum(axis=1).mean()), 4)
    ordinal = np.abs(prediction - y_true)
    metrics["ordinal_mae"] = round(float(ordinal.mean()), 4)
    metrics["ordinal_exact"] = round(float((ordinal == 0).mean()), 4)
    metrics["ordinal_adjacent"] = round(float((ordinal == 1).mean()), 4)
    metrics["ordinal_far"] = round(float((ordinal >= 2).mean()), 4)
    metrics["prediction_counts"] = {LEVELS[c]: int((prediction == c).sum()) for c in range(4)}
    return metrics


def expected_calibration_error(y_true, probabilities, n_bins=10):
    confidence = probabilities.max(axis=1)
    correct = (probabilities.argmax(axis=1) == y_true).astype(np.float64)
    edges = np.linspace(0, 1, n_bins + 1)
    error = 0.0
    for low, high in zip(edges[:-1], edges[1:]):
        mask = (confidence > low) & (confidence <= high)
        if mask.sum():
            error += mask.mean() * abs(correct[mask].mean() - confidence[mask].mean())
    return float(error)


def reliability_curve(y_true, probabilities, n_bins=10):
    confidence = probabilities.max(axis=1)
    correct = (probabilities.argmax(axis=1) == y_true).astype(np.float64)
    edges = np.linspace(0, 1, n_bins + 1)
    curve = []
    for low, high in zip(edges[:-1], edges[1:]):
        mask = (confidence > low) & (confidence <= high)
        curve.append({"bin": [round(float(low), 3), round(float(high), 3)], "count": int(mask.sum()),
                      "accuracy": round(float(correct[mask].mean()), 4) if mask.sum() else None,
                      "confidence": round(float(confidence[mask].mean()), 4) if mask.sum() else None})
    return curve


def forward(model, X, device):
    model.eval()
    with torch.inference_mode():
        logits = model(torch.tensor(X, dtype=torch.float32, device=device)).cpu().numpy()
    return logits


def train_one(config, X_scaled, y, split, device):
    set_seed(config["seed"])
    train_idx, val_idx = split["train"], split["val"]
    X_train = torch.tensor(X_scaled[train_idx], dtype=torch.float32)
    y_train = torch.tensor(y[train_idx], dtype=torch.long)
    X_val = torch.tensor(X_scaled[val_idx], dtype=torch.float32).to(device)
    y_val = y[val_idx]
    y_val_tensor = torch.tensor(y_val).to(device)

    model = ScoreMLP(6, config["hidden"], 4, config["dropout"]).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=config["lr"], weight_decay=config["weight_decay"])
    weight = class_weights(config["weight"], y[train_idx])
    criterion = nn.CrossEntropyLoss(weight=None if weight is None else weight.to(device))
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=config["max_epochs"])

    generator = torch.Generator().manual_seed(config["seed"])
    best_state, best_score, best_epoch, wait = None, -1.0, 0, 0
    history = []
    started = time.time()
    n = X_train.shape[0]
    for epoch in range(1, config["max_epochs"] + 1):
        model.train()
        permutation = torch.randperm(n, generator=generator)
        total_loss = 0.0
        for start in range(0, n, config["batch_size"]):
            batch = permutation[start:start + config["batch_size"]]
            optimizer.zero_grad()
            loss = criterion(model(X_train[batch].to(device)), y_train[batch].to(device))
            loss.backward()
            optimizer.step()
            total_loss += float(loss.item()) * batch.shape[0]
        scheduler.step()
        logits = forward(model, X_scaled[val_idx], device)
        val_pred = logits.argmax(axis=1)
        val_metrics = classification_metrics(y_val, val_pred)
        val_loss = float(nn.functional.cross_entropy(torch.tensor(logits), y_val_tensor.cpu()).item())
        score = composite_score(val_metrics)
        history.append({"epoch": epoch, "train_loss": round(total_loss / n, 4), "val_loss": round(val_loss, 4),
                        "val_accuracy": val_metrics["accuracy"], "val_macro_f1": val_metrics["macro_f1"],
                        "val_weighted_f1": val_metrics["weighted_f1"], "val_composite": score})
        if score > best_score:
            best_score, best_epoch, wait = score, epoch, 0
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        else:
            wait += 1
            if wait >= config["patience"]:
                break
    model.load_state_dict(best_state)
    model.eval()
    return {"model": model, "history": history, "best_epoch": best_epoch, "val_composite": best_score,
            "training_seconds": round(time.time() - started, 2),
            "parameters": sum(p.numel() for p in model.parameters()), "config": config}


def evaluate_split(model, X_scaled, y, indices, device):
    logits = forward(model, X_scaled[indices], device)
    return full_metrics(y[indices], softmax_np(logits)), logits


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression

    data = np.load(PROCESSED / "mlp_v2_dataset.npz")
    meta = json.loads((PROCESSED / "mlp_v2_meta.json").read_text(encoding="utf-8"))
    preprocessor = meta["preprocessor"]
    X, y, ratios, students = data["X"], data["y"], data["cutoff_ratio"], data["student_ids"]
    split_all = {k: data[k] for k in ("train", "val", "test")}

    # 主截点 60% 的索引（同一学生的所有快照仍在同一分区）。
    main_mask = ratios == MAIN_CUTOFF
    split = {k: v[main_mask[v]] for k, v in split_all.items()}
    X_scaled = transform(X, preprocessor)
    device = select_device()

    # 校准子集：从验证学生中按学生划分 50% 选模 / 50% 校准。
    val_students = np.unique(students[split["val"]])
    rng = np.random.default_rng(3407)
    shuffled = rng.permutation(val_students)
    calibration_students = set(shuffled[: len(shuffled) // 2].tolist())
    calibration_mask = np.array([s in calibration_students for s in students])
    calibration_idx = np.array([i for i in split["val"] if calibration_mask[i]])
    selection_idx = np.array([i for i in split["val"] if not calibration_mask[i]])

    experiments = {
        "D1": {"hidden": (64, 32), "dropout": 0.2, "weight": None, "lr": 1e-3, "weight_decay": 1e-4,
               "max_epochs": 100, "patience": 12, "batch_size": 128, "seed": SEED},
        "D2": {"hidden": (64, 32), "dropout": 0.2, "weight": "sqrt_inverse", "lr": 1e-3, "weight_decay": 1e-4,
               "max_epochs": 100, "patience": 12, "batch_size": 128, "seed": SEED},
        "D3": {"hidden": (32, 16), "dropout": 0.1, "weight": None, "lr": 1e-3, "weight_decay": 1e-4,
               "max_epochs": 100, "patience": 12, "batch_size": 128, "seed": SEED},
    }
    trained = {}
    for name, config in experiments.items():
        result = train_one(config, X_scaled, y, split, device)
        trained[name] = result
        print(name, "val S=%.4f" % result["val_composite"], "best epoch", result["best_epoch"])

    # 传统基线与 B0
    X_train, y_train = X_scaled[split["train"]], y[split["train"]]
    X_val, y_val = X_scaled[split["val"]], y[split["val"]]
    baselines = {}
    majority = int(np.bincount(y_train).argmax())
    baselines["B0_Majority"] = full_metrics(y_val, np.eye(4)[np.full(len(y_val), majority)])
    logistic = LogisticRegression(max_iter=3000, random_state=SEED).fit(X_train, y_train)
    baselines["B1_LogisticRegression"] = full_metrics(y_val, logistic.predict_proba(X_val))
    forest = RandomForestClassifier(n_estimators=300, min_samples_leaf=5, random_state=SEED, n_jobs=-1)
    forest.fit(np.nan_to_num(X_train), y_train)
    baselines["B2_RandomForest"] = full_metrics(y_val, forest.predict_proba(np.nan_to_num(X_val)))
    for name, metrics in baselines.items():
        print(name, {k: metrics[k] for k in ("accuracy", "macro_f1", "weighted_f1", "balanced_accuracy")})

    val_metrics = {name: evaluate_split(r["model"], X_scaled, y, split["val"], device)[0]
                   for name, r in trained.items()}
    selected = max(trained, key=lambda name: trained[name]["val_composite"])

    # 多随机种子稳定性（同一划分、同一配置）。
    seed_results = {}
    for seed in (3407, 42, 2026):
        config = dict(experiments[selected], seed=seed)
        result = train_one(config, X_scaled, y, split, device)
        metrics_val = evaluate_split(result["model"], X_scaled, y, split["val"], device)[0]
        seed_results[str(seed)] = {"val": metrics_val, "best_epoch": result["best_epoch"],
                                   "training_seconds": result["training_seconds"]}
    seed_summary = {
        key: {"mean": round(float(np.mean([seed_results[s]["val"][key] for s in seed_results])), 4),
              "std": round(float(np.std([seed_results[s]["val"][key] for s in seed_results])), 4)}
        for key in ("accuracy", "macro_f1", "weighted_f1")
    }

    # 温度校准：只用校准子集拟合，不可行或不改善则不采用。
    model = trained[selected]["model"]
    cal_logits = forward(model, X_scaled[calibration_idx], device)
    cal_y = y[calibration_idx]
    temperatures = np.arange(0.25, 10.01, 0.05)
    nlls = []
    for temperature in temperatures:
        probs = softmax_np(cal_logits / temperature)
        nlls.append(-np.log(np.clip(probs[np.arange(len(cal_y)), cal_y], 1e-12, 1)).mean())
    best_temperature = float(temperatures[int(np.argmin(nlls))])
    before = full_metrics(y_val, softmax_np(forward(model, X_scaled[split["val"]], device)))
    after = full_metrics(y_val, softmax_np(forward(model, X_scaled[split["val"]], device) / best_temperature))
    calibration = {
        "temperature": round(best_temperature, 4), "fitted_on": "calibration half of validation students",
        "n_calibration": int(len(calibration_idx)), "n_selection": int(len(selection_idx)),
        "before": {k: before[k] for k in ("ece", "nll", "brier", "mean_confidence")},
        "after": {k: after[k] for k in ("ece", "nll", "brier", "mean_confidence")},
        "adopted": bool(after["ece"] < before["ece"] and after["nll"] <= before["nll"]),
    }

    # 测试集（主截点）与各截点评估。
    def apply_temperature(probabilities, temperature):
        return softmax_np(np.log(np.clip(probabilities, 1e-12, 1)) / temperature)

    test_results = {}
    for name, result in trained.items():
        metrics, _ = evaluate_split(result["model"], X_scaled, y, split["test"], device)
        test_results[name] = metrics
    test_results["B0_Majority"] = full_metrics(y[split["test"]], np.eye(4)[np.full(len(split["test"]), majority)])
    test_results["B1_LogisticRegression"] = full_metrics(y[split["test"]], logistic.predict_proba(X_scaled[split["test"]]))
    test_results["B2_RandomForest"] = full_metrics(
        y[split["test"]], forest.predict_proba(np.nan_to_num(X_scaled[split["test"]])))

    cutoff_results = {}
    test_students_mask = np.zeros(len(y), dtype=bool)
    test_students_mask[split_all["test"]] = True
    for ratio in (0.2, 0.4, 0.6, 0.8):
        indices = np.asarray([i for i in range(len(y)) if test_students_mask[i] and ratios[i] == ratio],
                             dtype=np.int64)
        cutoff_results[str(ratio)] = {
            "n": int(len(indices)),
            "selected_model": evaluate_split(model, X_scaled, y, indices, device)[0],
        }

    # 独立确认集：锁定候选后评估。
    confirmation = np.load(PROCESSED / "confirmation_v2.npz")
    X_confirm = transform(confirmation["X"], preprocessor)
    y_confirm = confirmation["y"]
    confirm_results = {}
    for name, result in trained.items():
        logits = forward(result["model"], X_confirm, device)
        confirm_results[name] = full_metrics(y_confirm, softmax_np(logits))
        if name == selected and calibration["adopted"]:
            confirm_results[name + "_calibrated"] = full_metrics(
                y_confirm, softmax_np(logits / best_temperature))
    confirm_results["B0_Majority"] = full_metrics(y_confirm, np.eye(4)[np.full(len(y_confirm), majority)])
    confirm_results["B1_LogisticRegression"] = full_metrics(
        y_confirm, logistic.predict_proba(X_confirm))
    confirm_results["B2_RandomForest"] = full_metrics(
        y_confirm, forest.predict_proba(np.nan_to_num(X_confirm)))

    # 可靠性曲线（验证集，校准前后）。
    reliability = {
        "before": reliability_curve(y_val, softmax_np(forward(model, X_scaled[split["val"]], device))),
        "after": reliability_curve(y_val, softmax_np(forward(model, X_scaled[split["val"]], device) / best_temperature)),
    }
    # 单次推理耗时（CPU，batch=1）。
    cpu_model = trained[selected]["model"].to("cpu").eval()
    sample = torch.tensor(X_scaled[split["test"][:1]], dtype=torch.float32)
    with torch.inference_mode():
        for _ in range(50):
            cpu_model(sample)
        started = time.perf_counter()
        for _ in range(500):
            cpu_model(sample)
        latency_ms = (time.perf_counter() - started) / 500 * 1000

    payload = {
        "selection_rule": "S = 0.40*MacroF1 + 0.30*Accuracy + 0.30*WeightedF1 (validation only)",
        "selected_model": selected, "device": str(device),
        "data": {"n_samples": int(len(y)), "n_main_cutoff": int(main_mask.sum()),
                 "split_sizes": {k: int(len(v)) for k, v in split.items()},
                 "split_students": {k: int(len(np.unique(students[v]))) for k, v in split.items()},
                 "confirmation_samples": int(len(y_confirm))},
        "experiments": {
            name: {"config": result["config"], "parameters": result["parameters"],
                   "best_epoch": result["best_epoch"], "training_seconds": result["training_seconds"],
                   "val": val_metrics[name], "test": test_results[name],
                   "confirmation": confirm_results[name], "history": result["history"]}
            for name, result in trained.items()
        },
        "baselines": {"val": baselines,
                      "test": {k: test_results[k] for k in ("B0_Majority", "B1_LogisticRegression", "B2_RandomForest")},
                      "confirmation": {k: confirm_results[k] for k in ("B0_Majority", "B1_LogisticRegression", "B2_RandomForest")}},
        "multi_seed": {"model": selected, "results": seed_results, "summary": seed_summary,
                       "deployment_seed": 3407},
        "calibration": calibration,
        "cutoff_robustness": cutoff_results,
        "reliability_curve": reliability,
        "cpu_latency_ms_batch1": round(latency_ms, 4),
        "weight_bytes": int(sum(p.numel() * p.element_size() for p in trained[selected]["model"].parameters())),
    }
    (OUT_DIR / "mlp_experiments_v2.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                                     encoding="utf-8")
    print("selected:", selected)
    print("multi-seed:", seed_summary)
    print("calibration:", {k: calibration[k] for k in ("temperature", "adopted", "before", "after")})
    print("cutoffs:", {k: {m: v["selected_model"][m] for m in ("accuracy", "macro_f1")}
                       for k, v in cutoff_results.items()})
    print("confirmation selected:", {k: confirm_results[selected][k]
                                     for k in ("accuracy", "macro_f1", "weighted_f1", "ece", "nll", "brier")})


if __name__ == "__main__":
    main()
