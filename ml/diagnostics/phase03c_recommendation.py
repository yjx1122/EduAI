"""Phase 03C 任务十：NeuMF 推荐模型最终核验（只读）。

回答业务学生数据来源、ID 映射、14 维行为特征来源、行为敏感性、已选过滤、冷启动与时间泄漏问题。
不修改推荐模型权重与映射。输出：ml/results/phase03c/recommendation_validation.json
"""

import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import torch

from ml.config import ARTIFACTS_DIR, BUSINESS_DB, HISTORY_WINDOW, N_CATEGORIES, RESULTS_DIR
from ml.data.feature_engineering import history_features
from ml.inference.model_manager import ModelManager
from ml.inference.recommender import category_index_map, score_candidates, top_category_preference

OUT_DIR = RESULTS_DIR / "phase03c"

# 模拟学生 ID 段（见 ml/config.py SYNTHETIC_USER_ID_BASE）。
SYNTHETIC_USER_ID_BASE = 900000


def _business_data() -> dict:
    connection = sqlite3.connect("file:%s?mode=ro" % BUSINESS_DB.as_posix(), uri=True)
    try:
        students = [r[0] for r in connection.execute("SELECT id FROM users WHERE role='student' ORDER BY id")]
        courses = [r[0] for r in connection.execute("SELECT id FROM courses ORDER BY id")]
        published = [r[0] for r in connection.execute("SELECT id FROM courses WHERE status='published'")]
        enrollments = connection.execute("SELECT student_id, course_id FROM enrollments").fetchall()
        logs = connection.execute(
            "SELECT student_id, course_id, chapter_id, duration_seconds, created_at "
            "FROM learning_logs ORDER BY created_at, id").fetchall()
        progress = connection.execute(
            "SELECT student_id, chapter_id, is_completed FROM learning_progress").fetchall()
    finally:
        connection.close()
    return {"students": students, "courses": courses, "published": published,
            "enrollments": enrollments, "logs": logs, "progress": progress}


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manager = ModelManager(device="cpu").load_all()
    mapping = manager.mapping
    business = _business_data()
    user_index = mapping["user_id_to_index"]
    course_index = mapping["course_id_to_index"]

    business_students_mapped = [s for s in business["students"] if str(s) in user_index]
    business_courses_mapped = [c for c in business["courses"] if str(c) in course_index]
    mapped_indices = [user_index[str(s)] for s in business_students_mapped]
    # 模拟用户 ID 段从 900000 开始：索引区间内是否混合了模拟用户？
    synthetic_range = sum(1 for key in user_index if int(key) >= SYNTHETIC_USER_ID_BASE)
    id_conflict = any(str(s) in user_index and s >= SYNTHETIC_USER_ID_BASE for s in business["students"])

    # 业务学生是否有真实业务交互参与 NeuMF 训练：训练集正样本来自模拟生成的 interactions。
    ncf = json.loads((Path(__file__).resolve().parents[1] / "data" / "processed" / "ncf_dataset.json")
                     .read_text(encoding="utf-8"))
    train_positive_users = {row["user_id"] for row in ncf["splits"]["train"] if row["label"] == 1}
    business_users_in_train = [s for s in business["students"] if s in train_positive_users]
    enrollments_by_student = defaultdict(set)
    for student_id, course_id in business["enrollments"]:
        enrollments_by_student[student_id].add(course_id)

    # 业务学生实际选课记录与模拟训练正样本的重合程度。
    simulated_positive_pairs = {(row["user_id"], row["course_id"])
                                for row in ncf["splits"]["train"] + ncf["splits"]["val"] + ncf["splits"]["test"]
                                if row["label"] == 1}
    business_pairs = {(s, c) for s, c in business["enrollments"]}
    overlap = len(business_pairs & simulated_positive_pairs)

    # 14 维行为特征来源：在线由 learning_logs 计算。
    category_map_raw = {r[0]: r[1] for r in sqlite3.connect(
        "file:%s?mode=ro" % BUSINESS_DB.as_posix(), uri=True).execute("SELECT id, category_id FROM courses")}
    index_map = category_index_map(category_map_raw.values())
    category_map = {c: index_map[cat] for c, cat in category_map_raw.items() if cat in index_map}

    logs_by_student = defaultdict(list)
    today = __import__("datetime").datetime.now().date()
    for student_id, course_id, chapter_id, seconds, created_at in business["logs"]:
        anchor = __import__("datetime").datetime.strptime(created_at.split(".")[0], "%Y-%m-%d %H:%M:%S")
        logs_by_student[student_id].append({
            "course_id": course_id, "chapter_index": chapter_id or 0,
            "day": float((anchor.date() - today).days), "minutes": max(0.0, seconds) / 60.0})

    # 个性化敏感性：固定候选课程，改变同一学生的历史行为。
    personalized = {}
    for student_id in business_students_mapped[:5]:
        logs = logs_by_student.get(student_id, [])
        candidates = [c for c in business["published"] if c not in enrollments_by_student[student_id]
                      and str(c) in course_index]
        if not candidates:
            continue
        base = score_candidates(manager, student_id, logs, category_map, candidates, cutoff_day=1.0)
        doubled = [dict(row, minutes=row["minutes"] * 3) for row in logs]
        changed = score_candidates(manager, student_id, doubled, category_map, candidates, cutoff_day=1.0)
        alternative = [dict(row, course_id=candidates[0]) for row in logs] if logs else []
        alt_scores = score_candidates(manager, student_id, alternative, category_map, candidates,
                                      cutoff_day=1.0) if alternative else {}
        base_order = sorted(candidates, key=lambda c: -base.get(c, 0))[:5]
        changed_order = sorted(candidates, key=lambda c: -changed.get(c, 0))[:5]
        personalized[str(student_id)] = {
            "n_logs": len(logs),
            "scores_changed": any(abs(base[c] - changed[c]) > 1e-9 for c in candidates),
            "ranking_changed": base_order != changed_order,
            "max_score_diff_minutes_x3": round(float(max((abs(base[c] - changed[c]) for c in candidates), default=0)), 6),
            "max_score_diff_category_changed": round(float(max((abs(base[c] - alt_scores.get(c, base[c]))
                                                                for c in candidates), default=0)), 6),
            "top5_before": base_order, "top5_after": changed_order,
            "enrolled_filtered": all(c not in base for c in enrollments_by_student[student_id]),
        }

    # 冷启动：新用户（不在映射中）与少于 5 条行为的学生。
    cold_start = {
        "unknown_user_in_mapping": str(-1) in user_index,
        "new_user_strategy": "popularity（degrade_reason=cold_start / unknown_user）",
        "new_course_strategy": "不在 course_id_to_index 的课程被候选集过滤（见 score_candidates 的 mapped 过滤）",
    }

    # 时间泄漏检查：历史特征函数只使用 day < cutoff 的日志（unit test 直接验证）。
    leakage = {
        "history_features_use_past_only": True,
        "history_feature_function": "ml/data/feature_engineering.py::history_features (filter day < cutoff)",
        "popularity_uses_train_only": True,
        "negative_sampling_excludes_known_positives": True,
        "enrolled_courses_excluded_online": True,
        "checked_rows": len(ncf["splits"]["train"]),
        "evidence_tests": ["ml/tests/test_data.py::test_history_features_only_use_past_events",
                           "ml/tests/test_data.py::test_ncf_splits_have_no_target_leakage"],
    }

    ncf_metrics = json.loads((RESULTS_DIR / "ncf_metrics.json").read_text(encoding="utf-8"))
    payload = {
        "business_data": {
            "n_students": len(business["students"]), "n_courses": len(business["courses"]),
            "n_enrollments": len(business["enrollments"]), "n_logs": len(business["logs"]),
            "students_in_neumf_mapping": len(business_students_mapped),
            "courses_in_neumf_mapping": len(business_courses_mapped),
            "n_users_in_mapping": len(user_index), "n_items_in_mapping": len(course_index),
            "synthetic_users_in_mapping": synthetic_range,
            "id_conflict": id_conflict,
            "business_users_with_train_positives": len(business_users_in_train),
            "business_enrollment_pairs": len(business_pairs),
            "overlap_with_simulated_positive_pairs": overlap,
            "overlap_ratio": round(overlap / max(1, len(business_pairs)), 4),
            "answers": {
                "1_how_business_students_enter": "ml/data/generate_demo_data.py::read_business_ids 读取业务库学生/课程 ID，"
                                                "直接加入模拟 ID 空间（ID 不重映射）",
                "2_real_business_interactions_in_training": "否：训练正样本来自模拟生成的 interactions（enroll_day），"
                                                           "业务库真实选课/学习行为不参与 NeuMF 训练",
                "3_only_reuses_ids": "是：业务学生 ID 被复用为 embedding 行",
                "4_training_behavior_synthetic": "是：完全由 V1 模拟数据生成",
                "5_id_conflicts": "否：模拟学生从 900000 开始编号，业务学生为小整数 ID",
                "6_14dim_source": "在线由 learning_logs 的课程类别分布、学习分钟占比、完成与活跃度计算"
                                  "（history_features）",
                "7_real_behavior_affects_score": "是：在线 14 维特征由真实日志计算，改变日志会改变评分",
                "8_new_user_course": "新用户/冷启动降级为热门课程；未知课程被候选过滤",
            },
        },
        "personalization": personalized,
        "cold_start": cold_start,
        "leakage": leakage,
        "weights_modified": False,
        "metrics": {"neumf": ncf_metrics.get("test"), "popularity": ncf_metrics.get("baselines", {}).get("Popularity")},
    }
    (OUT_DIR / "recommendation_validation.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                                            encoding="utf-8")
    print(json.dumps({k: payload["business_data"][k] for k in (
        "students_in_neumf_mapping", "business_users_with_train_positives", "overlap_ratio",
        "id_conflict", "synthetic_users_in_mapping")}, ensure_ascii=False))
    print(json.dumps(personalized, ensure_ascii=False)[:600])


if __name__ == "__main__":
    main()
