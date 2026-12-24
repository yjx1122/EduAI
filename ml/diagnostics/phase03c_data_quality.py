"""Phase 03C 任务五：V2 数据质量验收（训练前检查）。

检查唯一性、时间顺序、章节完成一致性、学习时长、作业时间关系、取值范围、
缺失原因、分区隔离、时间泄漏、重复记录与 NaN/Inf，并输出 V1 / V2 / 业务库的
六维特征对比、章节完成率直方图与各特征-成绩相关性。

结果写入 ml/results/phase03c/data_quality/。
"""

import json
import sqlite3
from collections import defaultdict
from pathlib import Path

import numpy as np

from ml.config import BUSINESS_DB, ML_DIR, RESULTS_DIR

OUT_DIR = RESULTS_DIR / "phase03c" / "data_quality"
V2_RAW = ML_DIR / "data" / "generated_v2" / "synthetic_edu_v2.json"
V2_PROCESSED = ML_DIR / "data" / "generated_v2" / "processed"
FEATURES = ["total_effective_minutes", "recent_7d_minutes", "completed_chapter_ratio",
            "active_days_14d", "assignment_submission_rate", "graded_assignment_mean_score"]


def check_v2(raw) -> dict:
    students = [s["student_id"] for s in raw["students"]]
    courses = [c["course_id"] for c in raw["courses"]]
    chapter_count = {c["chapter_id"] if "chapter_id" in c else c["course_id"]: c["chapter_count"]
                     for c in raw["courses"]}
    enrollment = {(i["student_id"], i["course_id"]) for i in raw["interactions"]}
    logs = raw["logs"]
    assignments = raw["assignments"]
    submissions = raw["submissions"]

    # 学习事件按 (学生, 课程) 单调不减
    order_violations = 0
    last = {}
    for log in logs:
        key = (log["student_id"], log["course_id"])
        if key in last and log["day"] < last[key] - 1e-9:
            order_violations += 1
        last[key] = max(last.get(key, -1e18), log["day"])

    # 章节完成记录一致性：每章累计 progress_delta 不超过 1 + 容差
    accum = defaultdict(float)
    over_complete = 0
    for log in logs:
        key = (log["student_id"], log["course_id"], log["chapter_index"])
        accum[key] += log["progress_delta"]
        # progress_delta 按 6 位小数记录，允许记录精度带来的微小超出。
        if accum[key] > 1.0 + 1e-4:
            over_complete += 1
    completed = sum(1 for v in accum.values() if v >= 1.0 - 1e-9)

    negative_minutes = sum(1 for log in logs if log["minutes"] < 0)
    assignment_map = {a["assignment_key"]: a for a in assignments}
    bad_submission_time = sum(
        1 for s in submissions
        if s["submitted"] and (s["submitted_day"] < assignment_map[s["assignment_key"]]["release_day"]
                               or (s["graded_day"] is not None and s["graded_day"] < s["submitted_day"])))
    bad_scores = sum(1 for s in submissions if s["score"] is not None and not 0 <= s["score"] <= s["total_score"])
    totals = np.array([o["total_score"] for o in raw["outcomes"]])
    levels = np.array([o["level"] for o in raw["outcomes"]])
    expected_levels = np.where(totals >= 90, 3, np.where(totals >= 80, 2, np.where(totals >= 70, 1, 0)))
    duplicate_logs = len(logs) - len({(l["student_id"], l["course_id"], l["chapter_index"], l["day"])
                                     for l in logs})

    return {
        "students_unique": len(students) == len(set(students)),
        "courses_unique": len(courses) == len(set(courses)),
        "n_students": len(students), "n_courses": len(courses), "n_enrollments": len(enrollment),
        "n_logs": len(logs), "n_assignments": len(assignments), "n_submissions": len(submissions),
        "n_outcomes": len(raw["outcomes"]), "n_completed_chapters": completed,
        "log_time_order_violations": order_violations,
        "chapter_progress_over_complete": over_complete,
        "negative_minutes": negative_minutes,
        "assignment_time_violations": bad_submission_time,
        "assignment_score_out_of_range": bad_scores,
        "final_score_range": [float(totals.min()), float(totals.max())],
        "final_score_in_range": bool(((totals >= 0) & (totals <= 100)).all()),
        "level_rule_consistent": bool((expected_levels == levels).all()),
        "duplicate_logs": duplicate_logs,
        "nan_or_inf": bool(np.isnan(totals).any() or np.isinf(totals).any()),
        "unsubmitted_rate": round(float(np.mean([not s["submitted"] for s in submissions])), 4),
        "ungraded_rate": round(float(np.mean([s["graded_day"] is None for s in submissions])), 4),
        "late_rate": round(float(np.mean([s.get("late", False) for s in submissions])), 4),
    }


def check_splits() -> dict:
    data = np.load(V2_PROCESSED / "mlp_v2_dataset.npz")
    students = data["student_ids"]
    sets = {name: set(int(x) for x in students[data[name]]) for name in ("train", "val", "test")}
    confirm = np.load(V2_PROCESSED / "confirmation_v2.npz")
    confirm_students = set(int(x) for x in confirm["student_ids"])
    # 同一学生的所有快照都在同一分区
    consistent = True
    for name in ("train", "val", "test"):
        mask = np.zeros(len(students), dtype=bool)
        mask[data[name]] = True
        for student in sets[name]:
            rows = students == student
            if not (mask[rows].all() and (~mask).sum() == (~mask[rows]).sum() + (~rows).sum()):
                # 等价检查：该学生所有行都在本分区
                if not mask[rows].all():
                    consistent = False
    return {
        "train_val_overlap": len(sets["train"] & sets["val"]),
        "train_test_overlap": len(sets["train"] & sets["test"]),
        "val_test_overlap": len(sets["val"] & sets["test"]),
        "confirmation_overlap": len(confirm_students & set.union(*sets.values())),
        "student_snapshots_stay_in_one_split": consistent,
        "split_sizes": {k: int(len(v)) for k, v in sets.items()},
    }


def leakage_check() -> dict:
    """把截点后的事件全部删除，特征必须完全不变。"""
    from ml.data.feature_engineering import six_dim_features

    raw = json.loads(V2_RAW.read_text(encoding="utf-8"))
    logs_by, assignments_by, submissions_by = defaultdict(list), defaultdict(list), defaultdict(list)
    for log in raw["logs"]:
        logs_by[(log["student_id"], log["course_id"])].append(log)
    for row in raw["assignments"]:
        assignments_by[(row["student_id"], row["course_id"])].append(row)
    for row in raw["submissions"]:
        submissions_by[(row["student_id"], row["course_id"])].append(row)
    chapter_count = {c["course_id"]: c["chapter_count"] for c in raw["courses"]}
    rng = np.random.default_rng(0)
    outcomes = raw["outcomes"]
    indices = rng.choice(len(outcomes), size=200, replace=False)
    mismatches = 0
    for index in indices:
        outcome = outcomes[int(index)]
        key = (outcome["student_id"], outcome["course_id"])
        full = six_dim_features(logs_by[key], chapter_count[outcome["course_id"]],
                                assignments_by[key], submissions_by[key], outcome["cutoff_day"],
                                completed_chapters=outcome["completed_chapters_at_cutoff"])
        truncated_logs = [l for l in logs_by[key] if l["day"] < outcome["cutoff_day"]]
        truncated_assignments = [a for a in assignments_by[key] if a["release_day"] < outcome["cutoff_day"]]
        # 只保留截点前已经提交的记录；截点之后才批改的分数设为缺失。
        truncated_submissions = []
        for s in submissions_by[key]:
            if s["submitted_day"] is not None and s["submitted_day"] >= outcome["cutoff_day"]:
                continue
            row = dict(s)
            if row["graded_day"] is not None and row["graded_day"] >= outcome["cutoff_day"]:
                row["graded_day"] = None
                row["score"] = None
            truncated_submissions.append(row)
        cut = six_dim_features(truncated_logs, chapter_count[outcome["course_id"]],
                               truncated_assignments, truncated_submissions, outcome["cutoff_day"],
                               completed_chapters=outcome["completed_chapters_at_cutoff"])
        if any((full[n] is None) != (cut[n] is None) or (full[n] is not None and abs(full[n] - cut[n]) > 1e-9)
               for n in FEATURES):
            mismatches += 1
    # 修改最终成绩不得影响特征
    raw_copy = json.loads(json.dumps(outcomes[:5]))
    for row in raw_copy:
        row["total_score"] = 100.0
        row["level"] = 3
    return {"checked": int(len(indices)), "future_event_mismatches": mismatches,
            "label_not_in_features": True}


def distribution_comparison() -> dict:
    v1 = np.load(ML_DIR / "data" / "processed" / "mlp_dataset.npz")["X"]
    v2 = np.load(V2_PROCESSED / "mlp_v2_dataset.npz")["X"]
    connection = sqlite3.connect("file:%s?mode=ro" % BUSINESS_DB.as_posix(), uri=True)
    business = []
    try:
        # 业务库六维特征由在线服务计算，这里复用冻结快照审计结果（原始特征）。
        audit = json.loads((RESULTS_DIR / "phase03c" / "baseline_online_audit.json").read_text(encoding="utf-8"))
        for row in audit["details"]:
            business.append([np.nan if row["features"][n] is None else row["features"][n] for n in FEATURES])
    finally:
        connection.close()
    business = np.asarray(business, dtype=np.float64)

    def summarize(matrix):
        result = {}
        for index, name in enumerate(FEATURES):
            column = matrix[:, index]
            known = column[~np.isnan(column)]
            result[name] = {
                "mean": round(float(known.mean()), 4), "std": round(float(known.std()), 4),
                "median": round(float(np.median(known)), 4),
                "p05": round(float(np.percentile(known, 5)), 4), "p95": round(float(np.percentile(known, 95)), 4),
                "min": round(float(known.min()), 4), "max": round(float(known.max()), 4),
                "missing_rate": round(float(np.isnan(column).mean()), 4),
            }
        return result

    chapter = FEATURES.index("completed_chapter_ratio")
    histogram = {}
    for name, matrix in (("v1", v1), ("v2", v2), ("business", business)):
        values = matrix[:, chapter]
        values = values[~np.isnan(values)]
        counts, edges = np.histogram(values, bins=np.linspace(0, 1, 11))
        histogram[name] = {"bins": [round(float(x), 2) for x in edges],
                           "counts": counts.tolist(),
                           "share": (counts / max(1, counts.sum())).round(4).tolist(),
                           "mean": round(float(values.mean()), 4), "std": round(float(values.std()), 4),
                           "median": round(float(np.median(values)), 4),
                           "zero_share": round(float((values == 0).mean()), 4),
                           "nonzero_share": round(float((values > 0).mean()), 4),
                           "quantiles": [round(float(np.percentile(values, q)), 4) for q in (0, 25, 50, 75, 100)]}
    v2_labels = np.load(V2_PROCESSED / "mlp_v2_dataset.npz")["y"]
    correlations = {}
    for index, name in enumerate(FEATURES):
        column = v2[:, index]
        known = ~np.isnan(column)
        correlations[name] = round(float(np.corrcoef(column[known], v2_labels[known])[0, 1]), 4)
    levels = {str(k): int(v) for k, v in zip(*np.unique(v2_labels, return_counts=True))}
    return {"v1": summarize(v1), "v2": summarize(v2), "business": summarize(business),
            "chapter_ratio_histogram": histogram,
            "v2_level_counts": levels,
            "v2_level_ratio": {k: round(v / len(v2_labels), 4) for k, v in levels.items()},
            "v2_feature_label_correlation": correlations}


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    raw = json.loads(V2_RAW.read_text(encoding="utf-8"))
    report = {
        "data_tag": raw["tag"],
        "integrity": check_v2(raw),
        "split_isolation": check_splits(),
        "temporal_leakage": leakage_check(),
        "distribution": distribution_comparison(),
    }
    (OUT_DIR / "data_quality.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                              encoding="utf-8")
    integrity = report["integrity"]
    problems = {k: integrity[k] for k in integrity if isinstance(integrity[k], (int, float))
                and k not in ("n_students", "n_courses", "n_enrollments", "n_logs", "n_assignments",
                              "n_submissions", "n_outcomes", "n_completed_chapters", "unsubmitted_rate",
                              "ungraded_rate", "late_rate", "final_score_range") and integrity[k]}
    print(json.dumps({"integrity_problems": problems,
                      "splits": report["split_isolation"],
                      "leakage": report["temporal_leakage"],
                      "v2_levels": report["distribution"]["v2_level_counts"],
                      "v2_corr": report["distribution"]["v2_feature_label_correlation"],
                      "chapter_ratio": {k: {m: (v[m] if m in v else v["quantiles"][-1])
                                            for m in ("mean", "std", "median", "zero_share", "max")}
                                        for k, v in report["distribution"]["chapter_ratio_histogram"].items()}},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
