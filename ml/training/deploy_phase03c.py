"""Phase 03C 任务十一：保存并安全部署 V2 成绩预测模型（phase03c-v2）。

流程：
1. 读取 ml/results/phase03c/mlp_experiments_v2.json 中选择的模型配置并重新训练（主种子 3407）。
2. 写入候选目录 ml/artifacts/phase03c_candidate/（权重 + 全部配套配置 + manifest）。
3. 通过验收后，一致性更新在线产物：
   - ml/artifacts/mlp_best.pth
   - ml/artifacts/scaler.json
   - ml/artifacts/model_config.json 中的 mlp 段（ncf 段与 id_mapping / feature_schema 不动）
4. 备份 Phase 03B 在线权重到 ml/baselines/phase03b/rollback/，支持回滚。

用法：python -m ml.training.deploy_phase03c [--dry-run]
"""

import argparse
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

import numpy as np
import torch

from ml.config import ARTIFACTS_DIR, RESULTS_DIR, SEED, set_seed, select_device

CANDIDATE_DIR = ARTIFACTS_DIR / "phase03c_candidate"
OUT_DIR = RESULTS_DIR / "phase03c"
PROCESSED = Path(__file__).resolve().parents[1] / "data" / "generated_v2" / "processed"
ROLLBACK_DIR = Path(__file__).resolve().parents[1] / "baselines" / "phase03b" / "rollback"
VERSION = "phase03c-v2"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def retrain_selected():
    from ml.training.experiments_mlp_v2 import train_one, evaluate_split, MAIN_CUTOFF
    from ml.data.feature_engineering import transform

    payload = json.loads((OUT_DIR / "mlp_experiments_v2.json").read_text(encoding="utf-8"))
    selected = payload["selected_model"]
    config = payload["experiments"][selected]["config"]
    config["seed"] = SEED
    data = np.load(PROCESSED / "mlp_v2_dataset.npz")
    meta = json.loads((PROCESSED / "mlp_v2_meta.json").read_text(encoding="utf-8"))
    X, y, ratios = data["X"], data["y"], data["cutoff_ratio"]
    main_mask = ratios == MAIN_CUTOFF
    split = {k: data[k][main_mask[data[k]]] for k in ("train", "val", "test")}
    X_scaled = transform(X, meta["preprocessor"])
    device = select_device()
    result = train_one(config, X_scaled, y, split, device)
    val, _ = evaluate_split(result["model"], X_scaled, y, split["val"], device)
    test, _ = evaluate_split(result["model"], X_scaled, y, split["test"], device)
    return {"name": selected, "config": config, "result": result, "val": val, "test": test,
            "preprocessor": meta["preprocessor"], "payload": payload}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="只写候选目录，不更新在线产物")
    args = parser.parse_args()

    set_seed(SEED)
    trained = retrain_selected()
    model = trained["result"]["model"]
    CANDIDATE_DIR.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), CANDIDATE_DIR / "mlp_best.pth")

    preprocessor = trained["preprocessor"]
    (CANDIDATE_DIR / "scaler.json").write_text(json.dumps(preprocessor, indent=2), encoding="utf-8")
    feature_schema = {
        "feature_names": preprocessor["feature_names"],
        "features": {
            "total_effective_minutes": {"unit": "minute", "range": "[0, inf)", "missing": "0（无学习记录）"},
            "recent_7d_minutes": {"unit": "minute", "range": "[0, inf)", "missing": "0"},
            "completed_chapter_ratio": {"unit": "ratio", "range": "[0, 1]", "missing": "0"},
            "active_days_14d": {"unit": "day", "range": "[0, 14]", "missing": "0"},
            "assignment_submission_rate": {"unit": "ratio", "range": "[0, 1]", "missing": "None -> 训练集中位数"},
            "graded_assignment_mean_score": {"unit": "ratio", "range": "[0, 1]",
                                              "missing": "None -> 训练集中位数（不当作 0 分）"},
        },
        "preprocessing": "median impute (train only) -> z-score (train only)",
        "data_tag": "SYNTHETIC_EDUCATIONAL_DATA_V2",
    }
    (CANDIDATE_DIR / "feature_schema.json").write_text(json.dumps(feature_schema, ensure_ascii=False, indent=2),
                                                       encoding="utf-8")
    config = trained["config"]
    model_config = {
        "model": "ScoreMLP", "version": VERSION, "input_dim": 6, "hidden_dims": list(config["hidden"]),
        "output_dim": 4, "dropout": config["dropout"], "activation": "ReLU",
        "loss": "CrossEntropyLoss", "class_weight": config["weight"],
        "optimizer": "AdamW", "learning_rate": config["lr"], "weight_decay": config["weight_decay"],
        "batch_size": config["batch_size"], "max_epochs": config["max_epochs"],
        "early_stopping_patience": config["patience"], "best_epoch": trained["result"]["best_epoch"],
        "seed": SEED, "parameters": trained["result"]["parameters"],
        "trained_device": str(trained["result"].get("device", "unknown")),
        "feature_names": preprocessor["feature_names"],
        "temperature": trained["payload"]["calibration"]["temperature"],
        "temperature_adopted": trained["payload"]["calibration"]["adopted"],
    }
    (CANDIDATE_DIR / "model_config.json").write_text(json.dumps(model_config, ensure_ascii=False, indent=2),
                                                     encoding="utf-8")
    (CANDIDATE_DIR / "preprocessing_config.json").write_text(json.dumps({
        "method": preprocessor["method"], "fit_on": "V2 train students @ 60% cutoff only",
        "impute_median": preprocessor["impute_median"], "mean": preprocessor["mean"],
        "std": preprocessor["std"], "feature_names": preprocessor["feature_names"],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    (CANDIDATE_DIR / "calibration.json").write_text(json.dumps(
        trained["payload"]["calibration"], ensure_ascii=False, indent=2), encoding="utf-8")
    metrics = {
        "data_tag": "SYNTHETIC_EDUCATIONAL_DATA_V2", "selected_model": trained["name"],
        "val": trained["val"], "test": trained["test"],
        "confirmation": trained["payload"]["experiments"][trained["name"]]["confirmation"],
        "multi_seed": trained["payload"]["multi_seed"]["summary"],
        "cpu_latency_ms_batch1": trained["payload"]["cpu_latency_ms_batch1"],
    }
    (CANDIDATE_DIR / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2),
                                               encoding="utf-8")
    manifest = {
        "version": VERSION, "created_at": datetime.now().isoformat(timespec="seconds"),
        "training_data": "ml/data/generated_v2/synthetic_edu_v2.json (seed 3407)",
        "seed": SEED, "structure": "6 -> %s -> 4" % list(config["hidden"]),
        "input_features": preprocessor["feature_names"],
        "preprocessing": preprocessor["method"],
        "selection_rule": trained["payload"]["selection_rule"],
        "selected_model": trained["name"],
        "weight_sha256": sha256(CANDIDATE_DIR / "mlp_best.pth"),
        "deployed": not args.dry_run,
    }
    (CANDIDATE_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                                encoding="utf-8")

    if args.dry_run:
        print("candidate written (dry-run):", CANDIDATE_DIR)
        return

    # 一致性更新在线产物。
    ROLLBACK_DIR.mkdir(parents=True, exist_ok=True)
    for name in ("mlp_best.pth", "scaler.json", "model_config.json"):
        source = ARTIFACTS_DIR / name
        target = ROLLBACK_DIR / name
        if source.exists() and not target.exists():
            shutil.copy2(source, target)
    (ROLLBACK_DIR / "README.md").write_text(
        "Phase 03B 在线产物回滚备份（phase03c-v2 部署前）。\n"
        "回滚：把本目录的 mlp_best.pth / scaler.json / model_config.json 覆盖回 ml/artifacts/ 并重启后端。\n",
        encoding="utf-8")

    shutil.copy2(CANDIDATE_DIR / "mlp_best.pth", ARTIFACTS_DIR / "mlp_best.pth")
    shutil.copy2(CANDIDATE_DIR / "scaler.json", ARTIFACTS_DIR / "scaler.json")
    config_path = ARTIFACTS_DIR / "model_config.json"
    merged = json.loads(config_path.read_text(encoding="utf-8"))
    merged["mlp"] = model_config
    config_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    print("deployed:", VERSION, "->", ARTIFACTS_DIR)
    print("ncf untouched:", merged["ncf"]["version"])


if __name__ == "__main__":
    main()
