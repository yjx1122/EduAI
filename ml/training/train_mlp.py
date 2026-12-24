"""训练 M5 学习成绩等级预测 MLP。

- 使用 prepare_dataset 生成的按学生分组划分（70/15/15）。
- 标准化与缺失值填补参数只在训练集拟合，验证/测试集直接复用。
- 以验证集 Macro-F1 选择最优模型，必要时使用类别权重。
- 同时运行 Majority Class 与 Logistic Regression 基线。
"""

import csv
import json
import time
from typing import Dict

import numpy as np
import torch
from torch import nn

from ml.config import (
    ARTIFACTS_DIR, MLP_BATCH_SIZE, MLP_DROPOUT, MLP_HIDDEN_DIMS, MLP_INPUT_DIM, MLP_LR,
    MLP_MAX_EPOCHS, MLP_OUTPUT_DIM, MLP_PATIENCE, MLP_WEIGHT_DECAY, PROCESSED_DIR, RESULTS_DIR, SEED,
    set_seed, select_device,
)
from ml.models.score_mlp import ScoreMLP
from ml.training.baselines import logistic_regression_baseline, majority_baseline
from ml.training.evaluate import classification_metrics


def load_mlp_dataset() -> Dict:
    data = np.load(PROCESSED_DIR / "mlp_dataset.npz")
    meta = json.loads((PROCESSED_DIR / "mlp_meta.json").read_text(encoding="utf-8"))
    return {
        "X": data["X"], "y": data["y"],
        "train": data["train"], "val": data["val"], "test": data["test"], "meta": meta,
    }


def train_mlp(device: torch.device, use_class_weight: bool = True) -> Dict:
    set_seed(SEED)
    dataset = load_mlp_dataset()
    from ml.data.feature_engineering import transform

    preprocessor = dataset["meta"]["preprocessor"]
    X_all = transform(dataset["X"], preprocessor)
    y_all = dataset["y"]
    train_idx, val_idx, test_idx = dataset["train"], dataset["val"], dataset["test"]

    X_train = torch.tensor(X_all[train_idx], dtype=torch.float32)
    y_train = torch.tensor(y_all[train_idx], dtype=torch.long)
    X_val = torch.tensor(X_all[val_idx], dtype=torch.float32).to(device)
    y_val = y_all[val_idx]
    X_test = torch.tensor(X_all[test_idx], dtype=torch.float32).to(device)
    y_test = y_all[test_idx]

    model = ScoreMLP(MLP_INPUT_DIM, MLP_HIDDEN_DIMS, MLP_OUTPUT_DIM, MLP_DROPOUT).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=MLP_LR, weight_decay=MLP_WEIGHT_DECAY)
    weight = None
    if use_class_weight:
        counts = np.bincount(y_all[train_idx], minlength=MLP_OUTPUT_DIM).astype(np.float64)
        weight = torch.tensor(counts.sum() / (counts * MLP_OUTPUT_DIM), dtype=torch.float32).to(device)
    criterion = nn.CrossEntropyLoss(weight=weight)

    generator = torch.Generator().manual_seed(SEED)
    history, best_state, best_f1, best_epoch, wait = [], None, -1.0, 0, 0
    started = time.time()
    n = X_train.shape[0]
    for epoch in range(1, MLP_MAX_EPOCHS + 1):
        model.train()
        epoch_started = time.time()
        permutation = torch.randperm(n, generator=generator)
        total_loss = 0.0
        for start in range(0, n, MLP_BATCH_SIZE):
            batch = permutation[start:start + MLP_BATCH_SIZE]
            optimizer.zero_grad()
            logits = model(X_train[batch].to(device))
            loss = criterion(logits, y_train[batch].to(device))
            loss.backward()
            optimizer.step()
            total_loss += float(loss.item()) * batch.shape[0]
        model.eval()
        with torch.inference_mode():
            val_logits = model(X_val)
            val_loss = float(criterion(val_logits, torch.tensor(y_val).to(device)).item())
            val_pred = val_logits.argmax(dim=1).cpu().numpy()
        val_metrics = classification_metrics(y_val, val_pred)
        row = {
            "epoch": epoch, "train_loss": round(total_loss / n, 4), "val_loss": round(val_loss, 4),
            "val_accuracy": val_metrics["accuracy"], "val_macro_f1": val_metrics["macro_f1"],
            "learning_rate": MLP_LR, "elapsed_time": round(time.time() - epoch_started, 2),
        }
        history.append(row)
        print(row)
        if val_metrics["macro_f1"] > best_f1:
            best_f1, best_epoch, wait = val_metrics["macro_f1"], epoch, 0
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        else:
            wait += 1
            if wait >= MLP_PATIENCE:
                print("early stopping at epoch", epoch)
                break
    model.load_state_dict(best_state)
    model.eval()
    with torch.inference_mode():
        test_pred = model(X_test).argmax(dim=1).cpu().numpy()
    test_metrics = classification_metrics(y_test, test_pred)
    elapsed = round(time.time() - started, 2)

    baselines = {
        "MajorityClass": majority_baseline(y_all[train_idx], y_test),
        "LogisticRegression": logistic_regression_baseline(
            X_all[train_idx], y_all[train_idx], X_all[test_idx], y_test),
        "MLP": test_metrics,
    }
    return {"model": model, "history": history, "test": test_metrics, "baselines": baselines,
            "best_epoch": best_epoch, "best_f1": best_f1, "elapsed": elapsed,
            "device": str(device), "n_params": sum(p.numel() for p in model.parameters()),
            "class_weight_used": use_class_weight}


def save_artifacts(result: Dict, dataset: Dict) -> Dict:
    torch.save(result["model"].state_dict(), ARTIFACTS_DIR / "mlp_best.pth")
    preprocessor = dataset["meta"]["preprocessor"]
    (ARTIFACTS_DIR / "scaler.json").write_text(json.dumps(preprocessor, indent=2), encoding="utf-8")
    config_path = ARTIFACTS_DIR / "model_config.json"
    merged = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    merged["mlp"] = {
        "model": "ScoreMLP", "version": "phase03a-v1", "input_dim": MLP_INPUT_DIM,
        "hidden_dims": list(MLP_HIDDEN_DIMS), "output_dim": MLP_OUTPUT_DIM,
        "dropout": MLP_DROPOUT, "feature_names": preprocessor["feature_names"],
        "parameters": int(result["n_params"]), "best_epoch": result["best_epoch"],
        "class_weight_used": result["class_weight_used"], "seed": SEED,
        "trained_device": result["device"], "training_seconds": result["elapsed"],
    }
    config_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")

    metrics = {
        "data_source": "synthetic", "data_tag": "SYNTHETIC_EDUCATIONAL_DATA",
        "test": result["test"], "baselines": result["baselines"],
        "best_epoch": result["best_epoch"], "best_val_macro_f1": result["best_f1"],
        "parameters": result["n_params"], "weight_bytes": (ARTIFACTS_DIR / "mlp_best.pth").stat().st_size,
        "training_seconds": result["elapsed"], "device": result["device"],
        "epochs_ran": len(result["history"]), "split_sizes": dataset["meta"]["split_sizes"],
        "class_counts": dataset["meta"]["class_counts"],
    }
    (RESULTS_DIR / "mlp_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2),
                                                  encoding="utf-8")
    with open(RESULTS_DIR / "mlp_history.csv", "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(result["history"][0].keys()))
        writer.writeheader()
        writer.writerows(result["history"])
    return metrics


def main() -> None:
    device = select_device()
    print("device:", device)
    dataset = load_mlp_dataset()
    result = train_mlp(device)
    metrics = save_artifacts(result, dataset)
    for name, values in metrics["baselines"].items():
        print(name, {k: values[k] for k in ("accuracy", "macro_f1", "weighted_f1")})


if __name__ == "__main__":
    main()
