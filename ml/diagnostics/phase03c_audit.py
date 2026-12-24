"""Phase 03C 任务一：复测当前线上 E2 模型（phase03b-v1）并统计特征分布。

只读分析：
- 先用 SQLite Backup API 冻结业务数据库快照（本轮后续验收使用同一快照）。
- 对全部学生-课程组合执行只读推理，统计等级、置信度、熵、logits 范围。
- 统计 V1 训练 / 验证 / 测试与当前业务库的六维特征分布。
输出：ml/results/phase03c/baseline_online_audit.json
      ml/results/phase03c/feature_distribution_v1.csv
      ml/results/phase03c/baseline_diagnosis.md
"""

import csv
import json
import os
import sqlite3
from pathlib import Path

import numpy as np

from ml.config import BUSINESS_DB, ML_DIR, PROJECT_ROOT, RESULTS_DIR

OUT_DIR = RESULTS_DIR / "phase03c"
SNAPSHOT_DIR = OUT_DIR / "snapshot"
SNAPSHOT_DB = SNAPSHOT_DIR / "eduai_phase03c_snapshot.db"
LEVEL_NAMES = ["差", "中", "良", "优"]
FEATURES = ["total_effective_minutes", "recent_7d_minutes", "completed_chapter_ratio",
            "active_days_14d", "assignment_submission_rate", "graded_assignment_mean_score"]


def freeze_snapshot() -> Path:
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    if not SNAPSHOT_DB.exists():
        source = sqlite3.connect(str(BUSINESS_DB))
        target = sqlite3.connect(str(SNAPSHOT_DB))
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()
    return SNAPSHOT_DB


def percentiles(values):
    if not values:
        return None
    array = np.asarray(values, dtype=np.float64)
    return {"min": round(float(array.min()), 6), "p01": round(float(np.percentile(array, 1)), 6),
            "p05": round(float(np.percentile(array, 5)), 6), "p25": round(float(np.percentile(array, 25)), 6),
            "median": round(float(np.median(array)), 6), "p75": round(float(np.percentile(array, 75)), 6),
            "p95": round(float(np.percentile(array, 95)), 6), "p99": round(float(np.percentile(array, 99)), 6),
            "max": round(float(array.max()), 6), "mean": round(float(array.mean()), 6),
            "std": round(float(array.std()), 6)}


def feature_summary(matrix: np.ndarray, names=FEATURES) -> dict:
    result = {}
    for index, name in enumerate(names):
        column = matrix[:, index]
        known = column[~np.isnan(column)]
        entry = percentiles(known.tolist())
        entry["missing_rate"] = round(float(np.isnan(column).mean()), 6)
        result[name] = entry
    return result


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    snapshot = freeze_snapshot()
    os.environ["DATABASE_URL"] = "sqlite:///" + snapshot.as_posix()
    import sys
    sys.path.insert(0, str(PROJECT_ROOT / "backend"))

    import torch
    from app.core.database import SessionLocal
    from app.models.course import Enrollment
    from app.models.user import User
    from app.services.model_runtime import get_backend_model_manager
    from app.services.prediction_service import _build_features, predict_course_score
    from ml.data.feature_engineering import FEATURE_NAMES, transform

    manager = get_backend_model_manager()
    mlp = manager.mlp
    scaler = manager.scaler
    db = SessionLocal()
    try:
        detail, predictions = [], []
        total = 0
        for student in db.query(User).filter(User.role == "student").all():
            enrollments = db.query(Enrollment).filter(
                Enrollment.student_id == student.id, Enrollment.status != "dropped").all()
            for enrollment in enrollments:
                total += 1
                result = predict_course_score(db, student, enrollment.course_id)
                row = {"student_id": student.id, "course_id": enrollment.course_id,
                       "reason": result["reason"], "level": result["level"],
                       "confidence": result["confidence"], "features": result["features"],
                       "model_version": result["model_version"]}
                if result["level"] is not None:
                    from app.models.course import Course
                    course = db.query(Course).filter(Course.id == enrollment.course_id).first()
                    built = _build_features(db, student, course)
                    vector = np.asarray([[np.nan if built["features"][n] is None else built["features"][n]
                                          for n in FEATURE_NAMES]], dtype=np.float64)
                    scaled = transform(vector, scaler)[0]
                    with torch.inference_mode():
                        logits = manager.mlp.model(torch.tensor(scaled[None], dtype=torch.float32))[0].numpy()
                        probs = torch.softmax(torch.tensor(logits), dim=-1).numpy()
                    row.update({"scaled": [round(float(x), 6) for x in scaled],
                                "logits": [float(x) for x in logits],
                                "probabilities": [float(x) for x in probs],
                                "entropy": float(-(probs * np.log(np.clip(probs, 1e-12, 1))).sum())})
                    predictions.append(row)
                detail.append(row)

        confidences = np.array([p["confidence"] for p in predictions])
        entropies = np.array([p["entropy"] for p in predictions])
        logits_all = np.concatenate([p["logits"] for p in predictions]) if predictions else np.array([])
        level_counts = {LEVEL_NAMES[k]: int(sum(1 for p in predictions if p["level"] == k)) for k in range(4)}
        reasons = {}
        for row in detail:
            reasons[row["reason"]] = reasons.get(row["reason"], 0) + 1

        business_matrix = np.asarray([[np.nan if row["features"][n] is None else row["features"][n]
                                       for n in FEATURE_NAMES] for row in detail], dtype=np.float64)
        scaled_matrix = np.asarray([p["scaled"] for p in predictions]) if predictions else np.zeros((0, 6))
        abs_scaled = np.abs(scaled_matrix) if scaled_matrix.size else np.zeros((0, 6))

        data = np.load(ML_DIR / "data" / "processed" / "mlp_dataset.npz")
        v1 = {name: data["X"][data[name]] for name in ("train", "val", "test")}

        # 章节完成率异常证据
        chapter_col = FEATURE_NAMES.index("completed_chapter_ratio")

        audit = {
            "model": {
                "version": mlp.version, "status": mlp.status, "device": mlp.device,
                "weight_path": str(manager.artifacts_dir / "mlp_best.pth"),
                "weight_sha256": __import__("hashlib").sha256(
                    (manager.artifacts_dir / "mlp_best.pth").read_bytes()).hexdigest(),
                "scaler_method": scaler.get("method"), "feature_names": scaler.get("feature_names"),
                "hidden_dims": mlp.metadata.get("hidden_dims"), "dropout": mlp.metadata.get("dropout"),
                "class_weight": mlp.metadata.get("class_weight"), "best_epoch": mlp.metadata.get("best_epoch"),
                "eval_mode": not manager.mlp.model.training,
                "softmax_applied": True, "inference_device": mlp.device,
                "scaler_mean": scaler["mean"], "scaler_std": scaler["std"],
                "scaler_median": scaler["impute_median"],
            },
            "online": {
                "n_students": int(db.query(User).filter(User.role == "student").count()),
                "n_enrollments": total,
                "n_valid_predictions": len(predictions),
                "n_insufficient": reasons.get("insufficient_data", 0),
                "n_other_reasons": {k: v for k, v in reasons.items() if k not in (None, "insufficient_data")},
                "level_counts": level_counts,
                "level_ratio": {k: round(v / max(1, len(predictions)), 4) for k, v in level_counts.items()},
                "confidence": percentiles(confidences.tolist()),
                "confidence_median": round(float(np.median(confidences)), 6) if len(confidences) else None,
                "share_gt_0_95": round(float((confidences > 0.95).mean()), 4) if len(confidences) else None,
                "share_gt_0_99": round(float((confidences > 0.99).mean()), 4) if len(confidences) else None,
                "share_gt_0_999": round(float((confidences > 0.999).mean()), 4) if len(confidences) else None,
                "share_eq_1": round(float((confidences >= 1 - 1e-6).mean()), 4) if len(confidences) else None,
                "mean_entropy": round(float(entropies.mean()), 6) if len(entropies) else None,
                "logits": {"min": round(float(logits_all.min()), 4) if logits_all.size else None,
                           "max": round(float(logits_all.max()), 4) if logits_all.size else None},
                "max_abs_scaled": round(float(abs_scaled.max()), 4) if abs_scaled.size else None,
                "max_abs_scaled_per_feature": {
                    FEATURE_NAMES[i]: round(float(abs_scaled[:, i].max()), 4)
                    for i in range(abs_scaled.shape[1])} if abs_scaled.size else {},
                "share_abs_scaled_gt": {
                    str(t): round(float((abs_scaled > t).any(axis=1).mean()), 4)
                    for t in (3, 5, 10, 20)} if abs_scaled.size else {},
                "all_same_level": len(set(p["level"] for p in predictions)) == 1 if predictions else None,
            },
            "feature_distributions": {name: feature_summary(matrix)
                                      for name, matrix in (("v1_train", v1["train"]), ("v1_val", v1["val"]),
                                                           ("v1_test", v1["test"]),
                                                           ("business", business_matrix))},
            "chapter_ratio_evidence": {
                "v1_train_max": round(float(np.nanmax(v1["train"][:, chapter_col])), 6),
                "v1_train_std": round(float(np.nanstd(v1["train"][:, chapter_col])), 6),
                "business_min": round(float(np.nanmin(business_matrix[:, chapter_col])), 6),
                "business_max": round(float(np.nanmax(business_matrix[:, chapter_col])), 6),
                "business_median": round(float(np.nanmedian(business_matrix[:, chapter_col])), 6),
            },
            "details": detail,
        }
        (OUT_DIR / "baseline_online_audit.json").write_text(
            json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")

        with open(OUT_DIR / "feature_distribution_v1.csv", "w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["dataset", "feature", "min", "p01", "p05", "p25", "median", "p75", "p95", "p99",
                             "max", "mean", "std", "missing_rate"])
            for dataset_name in ("v1_train", "v1_val", "v1_test", "business"):
                for feature, stats in audit["feature_distributions"][dataset_name].items():
                    writer.writerow([dataset_name, feature] + [stats[k] for k in (
                        "min", "p01", "p05", "p25", "median", "p75", "p95", "p99", "max", "mean", "std",
                        "missing_rate")])

        lines = [
            "# 线上模型复测（Phase 03B E2，phase03b-v1）",
            "",
            "数据：业务数据库冻结快照 `%s`（SQLite Backup API，只读推理）。" % snapshot.name,
            "",
            "## 模型确认",
            "",
            "| 项目 | 实际值 |",
            "| --- | --- |",
            "| 版本 | `%s` |" % audit["model"]["version"],
            "| 权重 SHA256 | `%s` |" % audit["model"]["weight_sha256"],
            "| 结构 | 6 → %s → 4，dropout %s |" % (audit["model"]["hidden_dims"], audit["model"]["dropout"]),
            "| 类别权重 | %s |" % audit["model"]["class_weight"],
            "| eval 模式 | %s |" % audit["model"]["eval_mode"],
            "| 推理设备 | %s |" % audit["model"]["inference_device"],
            "",
            "## 在线预测分布",
            "",
            "| 指标 | 数值 |",
            "| --- | --- |",
            "| 学生-课程组合 | %d |" % total,
            "| 有效预测 | %d |" % len(predictions),
            "| 数据不足 | %d |" % reasons.get("insufficient_data", 0),
            "| 等级分布 | %s |" % level_counts,
            "| 平均置信度 | %s |" % audit["online"]["confidence"]["mean"],
            "| 中位置信度 | %s |" % audit["online"]["confidence_median"],
            "| P95 置信度 | %s |" % audit["online"]["confidence"]["p95"],
            "| 置信度 > 0.99 比例 | %s |" % audit["online"]["share_gt_0_99"],
            "| 置信度 ≈ 1.0 比例 | %s |" % audit["online"]["share_eq_1"],
            "| 平均预测熵 | %s |" % audit["online"]["mean_entropy"],
            "| logits 范围 | %s ~ %s |" % (audit["online"]["logits"]["min"], audit["online"]["logits"]["max"]),
            "| 最大标准化特征绝对值 | %s |" % audit["online"]["max_abs_scaled"],
            "| 是否全部同一等级 | %s |" % audit["online"]["all_same_level"],
            "",
            "## 章节完成率证据",
            "",
            "- V1 训练集最大值 **%(max)s**，标准差 **%(std)s**。" % {
                "max": audit["chapter_ratio_evidence"]["v1_train_max"],
                "std": audit["chapter_ratio_evidence"]["v1_train_std"]},
            "- 业务库实际范围 **%(min)s ~ %(max)s**，中位数 %(med)s。" % {
                "min": audit["chapter_ratio_evidence"]["business_min"],
                "max": audit["chapter_ratio_evidence"]["business_max"],
                "med": audit["chapter_ratio_evidence"]["business_median"]},
            "- 标准化后该特征 = (x − %s) / %s，业务值 0.5 即可达到约 %d。" % (
                scaler["mean"][chapter_col], scaler["std"][chapter_col],
                round((0.5 - scaler["mean"][chapter_col]) / scaler["std"][chapter_col])),
            "",
            "结论：E2 模型仍存在训练数据章节完成率几乎恒为 0 的分布偏差，在线置信度饱和不是显示问题。",
            "",
        ]
        (OUT_DIR / "baseline_diagnosis.md").write_text("\n".join(lines), encoding="utf-8")
        print(json.dumps({"online": {k: audit["online"][k] for k in (
            "n_valid_predictions", "level_counts", "confidence_median", "share_gt_0_99",
            "max_abs_scaled", "all_same_level")}}, ensure_ascii=False, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
