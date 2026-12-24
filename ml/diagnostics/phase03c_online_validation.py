"""Phase 03C 任务九：业务数据库真实在线验收（只读）。

在同一业务数据库冻结快照上，分别用 Phase 03B 在线模型与 Phase 03C 候选模型推理，
对比等级分布、置信度、熵与标准化特征极值；并生成 6 个典型学生案例。

不修改任何业务数据；候选模型从 ml/artifacts/phase03c_candidate/ 加载。
输出：ml/results/phase03c/online_validation.json
"""

import json
import os
import sys
from pathlib import Path

import numpy as np
import torch

from ml.config import GRADE_LEVEL_NAMES, PROJECT_ROOT, RESULTS_DIR
from ml.data.feature_engineering import FEATURE_NAMES, transform
from ml.models.score_mlp import ScoreMLP

OUT_DIR = RESULTS_DIR / "phase03c"
SNAPSHOT_DB = OUT_DIR / "snapshot" / "eduai_phase03c_snapshot.db"
CANDIDATE_DIR = PROJECT_ROOT / "ml" / "artifacts" / "phase03c_candidate"
LEVEL_NAMES = ["差", "中", "良", "优"]


def _load_candidate():
    config = json.loads((CANDIDATE_DIR / "model_config.json").read_text(encoding="utf-8"))
    scaler = json.loads((CANDIDATE_DIR / "scaler.json").read_text(encoding="utf-8"))
    model = ScoreMLP(6, tuple(config["hidden_dims"]), 4, config["dropout"])
    model.load_state_dict(torch.load(CANDIDATE_DIR / "mlp_best.pth", map_location="cpu", weights_only=True))
    model.eval()
    return model, scaler, config


def _predict(model, scaler, features):
    vector = np.asarray([[np.nan if features[n] is None else features[n] for n in FEATURE_NAMES]],
                        dtype=np.float64)
    scaled = transform(vector, scaler)[0]
    with torch.inference_mode():
        logits = model(torch.tensor(scaled[None], dtype=torch.float32))[0].numpy()
        probabilities = torch.softmax(torch.tensor(logits), dim=-1).numpy()
    label = int(probabilities.argmax())
    return {"level": label, "level_label": GRADE_LEVEL_NAMES[label],
            "confidence": round(float(probabilities[label]), 4),
            "probabilities": [round(float(p), 4) for p in probabilities],
            "scaled": [round(float(x), 6) for x in scaled], "logits": [float(x) for x in logits],
            "entropy": float(-(probabilities * np.log(np.clip(probabilities, 1e-12, 1))).sum())}


def _summary(rows):
    confidences = np.array([r["confidence"] for r in rows]) if rows else np.array([])
    entropies = np.array([r["entropy"] for r in rows]) if rows else np.array([])
    scaled = np.abs(np.array([r["scaled"] for r in rows])) if rows else np.zeros((0, 6))
    counts = {LEVEL_NAMES[k]: int(sum(1 for r in rows if r["level"] == k)) for k in range(4)}
    return {
        "n": len(rows), "level_counts": counts,
        "mean_confidence": round(float(confidences.mean()), 4) if len(confidences) else None,
        "median_confidence": round(float(np.median(confidences)), 4) if len(confidences) else None,
        "p95_confidence": round(float(np.percentile(confidences, 95)), 4) if len(confidences) else None,
        "share_gt_0_99": round(float((confidences > 0.99).mean()), 4) if len(confidences) else None,
        "mean_entropy": round(float(entropies.mean()), 4) if len(entropies) else None,
        "max_abs_scaled": round(float(scaled.max()), 4) if scaled.size else None,
        "max_abs_scaled_per_feature": {FEATURE_NAMES[i]: round(float(scaled[:, i].max()), 4)
                                      for i in range(6)} if scaled.size else {},
        "all_same_level": len({r["level"] for r in rows}) == 1 if rows else None,
        "share_abs_scaled_gt": {str(t): round(float((scaled > t).any(axis=1).mean()), 4)
                               for t in (3, 5, 10, 20)} if scaled.size else {},
    }


CASES = {
    "A_low_effort": {"logs": [{"chapter_index": c, "day": -d, "minutes": 8.0, "progress_delta": 0.5}
                              for c, d in [(1, 20), (1, 18), (1, 16), (2, 14), (2, 12),
                                           (2, 10), (3, 8), (3, 6), (3, 4), (1, 2)]],
                     "completed": 1,
                     "submissions": [{"score": 45, "graded": True}, {"score": 50, "graded": True}]},
    "B_average": {"logs": [{"chapter_index": c, "day": -d, "minutes": 18.0, "progress_delta": 0.7}
                            for c, d in [(1, 25), (1, 22), (2, 18), (2, 15), (3, 12), (3, 9),
                                         (4, 6), (4, 4), (5, 2), (5, 1)]],
                   "completed": 3,
                   "submissions": [{"score": 72, "graded": True}, {"score": 78, "graded": True}]},
    "C_high_effort": {"logs": [{"chapter_index": c, "day": -d, "minutes": 35.0, "progress_delta": 1.0}
                                for c, d in [(1, 28), (1, 26), (2, 24), (2, 22), (3, 20), (3, 18),
                                             (4, 16), (4, 14), (5, 12), (5, 10), (6, 8), (6, 6)]],
                       "completed": 6,
                       "submissions": [{"score": 88, "graded": True}, {"score": 92, "graded": True}]},
    "D_many_minutes_low_scores": {"logs": [{"chapter_index": c, "day": -d, "minutes": 40.0, "progress_delta": 0.6}
                                            for c, d in [(1, 28), (2, 24), (3, 20), (4, 16), (5, 12), (6, 8),
                                                         (1, 6), (2, 5), (3, 4), (4, 3)]],
                                   "completed": 2,
                                   "submissions": [{"score": 55, "graded": True}, {"score": 60, "graded": True}]},
    "E_few_minutes_high_scores": {"logs": [{"chapter_index": c, "day": -d, "minutes": 10.0, "progress_delta": 0.8}
                                            for c, d in [(1, 15), (2, 12), (3, 9), (4, 6), (5, 3), (6, 2),
                                                         (7, 1), (8, 1), (9, 1), (10, 1)]],
                                   "completed": 4,
                                   "submissions": [{"score": 90, "graded": True}, {"score": 94, "graded": True}]},
    "F_new_student": {"logs": [], "completed": 0, "submissions": []},
}


def _case_features(case):
    logs = case["logs"]
    total = float(sum(l["minutes"] for l in logs))
    recent = float(sum(l["minutes"] for l in logs if l["day"] >= -7))
    active = float(len({int(l["day"]) for l in logs if l["day"] >= -14}))
    graded = [s["score"] / 100.0 for s in case["submissions"] if s["graded"]]
    published = len(case["submissions"]) or 2
    submitted = len(case["submissions"])
    return {
        "total_effective_minutes": total, "recent_7d_minutes": recent,
        "completed_chapter_ratio": round(case["completed"] / 10.0, 4), "active_days_14d": active,
        "assignment_submission_rate": round(submitted / published, 4) if published else None,
        "graded_assignment_mean_score": round(float(np.mean(graded)), 4) if graded else None,
    }


def main() -> None:
    os.environ["DATABASE_URL"] = "sqlite:///" + SNAPSHOT_DB.as_posix()
    sys.path.insert(0, str(PROJECT_ROOT / "backend"))
    from app.core.database import SessionLocal
    from app.models.course import Course, Enrollment
    from app.models.user import User
    from app.services.prediction_service import _build_features, predict_course_score

    candidate_model, candidate_scaler, candidate_config = _load_candidate()
    audit = json.loads((OUT_DIR / "baseline_online_audit.json").read_text(encoding="utf-8"))
    phase03b = _summary([
        {"level": row["level"], "confidence": row["confidence"], "scaled": row["scaled"],
         "entropy": row["entropy"], "logits": row["logits"]}
        for row in audit["details"] if row["level"] is not None and "scaled" in row])

    db = SessionLocal()
    try:
        rows, total, reasons = [], 0, {}
        for student in db.query(User).filter(User.role == "student").all():
            for enrollment in db.query(Enrollment).filter(
                    Enrollment.student_id == student.id, Enrollment.status != "dropped").all():
                total += 1
                course = db.query(Course).filter(Course.id == enrollment.course_id).first()
                built = _build_features(db, student, course)
                online = predict_course_score(db, student, enrollment.course_id)
                reasons[online["reason"]] = reasons.get(online["reason"], 0) + 1
                if online["level"] is None:
                    continue
                prediction = _predict(candidate_model, candidate_scaler, built["features"])
                rows.append({"student_id": student.id, "course_id": enrollment.course_id,
                             "features": built["features"], **prediction})
        phase03c = _summary(rows)
        phase03c["n_student_course_pairs"] = total
        phase03c["reasons"] = reasons
        phase03c["coverage"] = round(len(rows) / max(1, total), 4)
        phase03b["coverage"] = round(phase03b["n"] / max(1, total), 4)

        cases = {}
        for name, case in CASES.items():
            features = _case_features(case)
            cases[name] = {"features": features, **_predict(candidate_model, candidate_scaler, features)}
    finally:
        db.close()

    payload = {
        "candidate": {"version": candidate_config["version"],
                      "weight_sha256": __import__("hashlib").sha256(
                          (CANDIDATE_DIR / "mlp_best.pth").read_bytes()).hexdigest(),
                      "structure": candidate_config["hidden_dims"],
                      "temperature": candidate_config.get("temperature"),
                      "temperature_adopted": candidate_config.get("temperature_adopted")},
        "phase03b": phase03b, "phase03c": phase03c, "cases": cases,
        "note": "业务库无独立真实成绩标签，仅用于输入分布与运行质量检查，不代表真实教学场景准确率。",
    }
    (OUT_DIR / "online_validation.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                                    encoding="utf-8")
    for name in cases:
        print(name, cases[name]["level_label"], cases[name]["probabilities"])


if __name__ == "__main__":
    main()
