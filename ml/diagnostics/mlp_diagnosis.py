"""MLP 成绩预测诊断：特征一致性、在线预测分布、损失与训练策略。

只读分析，不修改任何业务数据。结果写入 ml/results/phase03b/mlp_diagnosis.json。
"""

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import torch

from ml.config import ARTIFACTS_DIR, PROCESSED_DIR, PROJECT_ROOT, RESULTS_DIR

OUT_DIR = RESULTS_DIR / "phase03b"
OUT_DIR.mkdir(parents=True, exist_ok=True)
LEVEL_NAMES = ["差", "中", "良", "优"]


def _percentiles(values):
    if not values:
        return None
    array = np.asarray(values, dtype=np.float64)
    return {
        "mean": round(float(array.mean()), 4),
        "median": round(float(np.median(array)), 4),
        "p95": round(float(np.percentile(array, 95)), 4),
        "max": round(float(array.max()), 4),
        "min": round(float(array.min()), 4),
    }


# ------------------------------------------------------------------ 1. 特征一致性
def check_feature_consistency():
    """同一份原始事件，分别走“离线”与“在线”特征构造，验证数值一致。"""
    from ml.data.feature_engineering import FEATURE_NAMES, six_dim_features, transform

    scaler = json.loads((ARTIFACTS_DIR / "scaler.json").read_text(encoding="utf-8"))
    logs = [
        {"course_id": 1, "chapter_index": 1, "day": -3, "minutes": 12.5, "progress_delta": 0.6},
        {"course_id": 1, "chapter_index": 1, "day": -2, "minutes": 8.0, "progress_delta": 0.5},
        {"course_id": 1, "chapter_index": 2, "day": -1, "minutes": 5.0, "progress_delta": 0.2},
    ]
    assignments = [{"assignment_key": "a1", "release_day": -5}, {"assignment_key": "a2", "release_day": -1}]
    submissions = [
        {"assignment_key": "a1", "submitted": True, "submitted_day": -4, "graded_day": -3,
         "score": 80.0, "score_ratio": 0.8},
        {"assignment_key": "a2", "submitted": False, "submitted_day": None, "graded_day": None,
         "score": None, "score_ratio": None},
    ]
    offline = six_dim_features(logs, 4, assignments, submissions, cutoff=0.0)
    online = six_dim_features(logs, 4, assignments, submissions, cutoff=1.0, completed_chapters=1)
    vector = np.asarray([[np.nan if offline[n] is None else offline[n] for n in FEATURE_NAMES]])
    offline_scaled = transform(vector, scaler)
    online_scaled = transform(np.asarray([[np.nan if online[n] is None else online[n] for n in FEATURE_NAMES]]), scaler)
    return {
        "feature_names": FEATURE_NAMES,
        "offline_raw": offline,
        "online_raw": online,
        "offline_scaled": [round(float(x), 6) for x in offline_scaled[0]],
        "online_scaled": [round(float(x), 6) for x in online_scaled[0]],
        "max_abs_diff_raw": round(max(abs((offline[n] or 0) - (online[n] or 0)) for n in FEATURE_NAMES), 6),
        "max_abs_diff_scaled": round(float(np.abs(offline_scaled - online_scaled).max()), 6),
    }


# ------------------------------------------------------------------ 2. 训练数据分布
def training_distribution():
    data = np.load(PROCESSED_DIR / "mlp_dataset.npz")
    meta = json.loads((PROCESSED_DIR / "mlp_meta.json").read_text(encoding="utf-8"))
    scaler = meta["preprocessor"]
    labels = data["y"]
    counts = Counter(labels.tolist())
    feature_stats = {}
    for index, name in enumerate(scaler["feature_names"]):
        column = data["X"][:, index]
        feature_stats[name] = {
            "missing": int(np.isnan(column).sum()),
            "median_impute": scaler["impute_median"][index],
            "mean_after_fit": scaler["mean"][index],
            "std_after_fit": scaler["std"][index],
            "min_observed": round(float(np.nanmin(column)), 4),
            "max_observed": round(float(np.nanmax(column)), 4),
        }
    return {"class_counts": {LEVEL_NAMES[k]: v for k, v in sorted(counts.items())},
            "features": feature_stats}


# ------------------------------------------------------------------ 3. 在线预测分布
def online_distribution():
    import os
    sys.path.insert(0, str(PROJECT_ROOT / "backend"))
    from app.core.database import SessionLocal
    from app.models.course import Enrollment
    from app.models.user import User
    from app.services.prediction_service import predict_course_score

    db = SessionLocal()
    try:
        manager = __import__("app.services.model_runtime", fromlist=["get_backend_model_manager"]).get_backend_model_manager()
        students = db.query(User).filter(User.role == "student").all()
        total, predictions = 0, []
        raw_rows = []
        for student in students:
            for enrollment in db.query(Enrollment).filter(
                    Enrollment.student_id == student.id, Enrollment.status != "dropped").all():
                total += 1
                result = predict_course_score(db, student, enrollment.course_id)
                if result["level"] is not None:
                    predictions.append({
                        "course_id": enrollment.course_id, "level": result["level"],
                        "confidence": result["confidence"], "features": result["features"],
                    })
                raw_rows.append({"student": student.username, "course_id": enrollment.course_id,
                                 "reason": result["reason"], "level": result["level"],
                                 "confidence": result["confidence"], "features": result["features"]})
        confidences = [p["confidence"] for p in predictions]
        level_counts = Counter(p["level"] for p in predictions)
        feature_ranges = {}
        if predictions:
            for name in predictions[0]["features"]:
                values = [p["features"][name] for p in predictions if p["features"][name] is not None]
                feature_ranges[name] = _percentiles(values)
        return {
            "total_student_course_pairs": total,
            "valid_predictions": len(predictions),
            "insufficient_or_blocked": total - len(predictions),
            "level_counts": {LEVEL_NAMES[k]: v for k, v in sorted(level_counts.items())},
            "confidence": _percentiles(confidences),
            "share_confidence_gt_0_99": round(float(np.mean([c > 0.99 for c in confidences])), 4) if confidences else None,
            "feature_ranges_online": feature_ranges,
            "details": raw_rows[:200],
        }
    finally:
        db.close()


# ------------------------------------------------------------------ 4. 概率饱和诊断
def saturation_diagnosis():
    """检查 logits 与 softmax 的原始数值（不四舍五入），确认 1.0 是显示还是饱和。"""
    from ml.inference.model_manager import ModelManager
    from ml.data.feature_engineering import transform

    manager = ModelManager(device="cpu").load_all()
    scaler = manager.scaler
    samples = {
        "centered_train_mean": [0.0] * 6,
        "one_std_above_ratio": [0.0, 0.0, 1.0, 0.0, 0.0, 0.0],
        "high_engagement": [1.0, 1.0, 1.0, 1.0, 1.0, 1.0],
    }
    result = {}
    with torch.inference_mode():
        for name, raw in samples.items():
            scaled = transform(np.asarray([raw]), scaler)
            logits = manager.mlp.model(torch.tensor(scaled, dtype=torch.float32))[0].numpy()
            probabilities = torch.softmax(torch.tensor(logits), dim=-1).numpy()
            result[name] = {
                "scaled_input": [round(float(x), 4) for x in scaled[0]],
                "logits_raw": [float(x) for x in logits],
                "probabilities_raw": [float(x) for x in probabilities],
                "top1_minus_top2_logit": float(np.sort(logits)[-1] - np.sort(logits)[-2]),
            }
    # 训练集上 logit 间隔的分布。
    data = np.load(PROCESSED_DIR / "mlp_dataset.npz")
    meta = json.loads((PROCESSED_DIR / "mlp_meta.json").read_text(encoding="utf-8"))
    X = transform(data["X"], meta["preprocessor"])
    with torch.inference_mode():
        logits_all = manager.mlp.model(torch.tensor(X, dtype=torch.float32)).numpy()
    sorted_logits = np.sort(logits_all, axis=1)
    margins = sorted_logits[:, -1] - sorted_logits[:, -2]
    return {
        "samples": result,
        "train_logit_margin": _percentiles(margins.tolist()),
        "train_share_margin_gt_5": round(float(np.mean(margins > 5)), 4),
        "weight_norm": round(float(sum(p.norm() for p in manager.mlp.model.parameters())), 4),
    }


# ------------------------------------------------------------------ 5. 损失与训练策略
def training_strategy_audit():
    from ml.training import train_mlp

    source = Path(train_mlp.__file__).read_text(encoding="utf-8")
    config = json.loads((ARTIFACTS_DIR / "model_config.json").read_text(encoding="utf-8"))["mlp"]
    return {
        "loss": "CrossEntropyLoss",
        "class_weight_used": config.get("class_weight_used"),
        "class_weight_formula": "counts.sum() / (counts * n_classes)  (逆频率)",
        "weighted_random_sampler": "WeightedRandomSampler" in source,
        "resampling": "resample" in source.lower(),
        "optimizer": "Adam",
        "weight_decay": 1e-3,
        "dropout": config.get("dropout"),
        "early_stopping": "验证集 Macro-F1，patience=5",
        "best_model_criterion": "validation macro_f1",
        "double_compensation": ("WeightedRandomSampler" in source) and bool(config.get("class_weight_used")),
    }


def main() -> None:
    report = {
        "feature_consistency": check_feature_consistency(),
        "training_distribution": training_distribution(),
        "online_distribution": online_distribution(),
        "saturation": saturation_diagnosis(),
        "training_strategy": training_strategy_audit(),
    }
    (OUT_DIR / "mlp_diagnosis.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "feature_consistency": {k: v for k, v in report["feature_consistency"].items()
                                if k.startswith("max_abs")},
        "online": {k: report["online_distribution"][k] for k in
                   ("total_student_course_pairs", "valid_predictions", "level_counts", "confidence",
                    "share_confidence_gt_0_99")},
        "saturation": report["saturation"]["train_logit_margin"],
        "strategy": {k: report["training_strategy"][k] for k in
                     ("class_weight_used", "double_compensation", "weight_decay")},
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
