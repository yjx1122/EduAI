"""把原始数据整理为 NCF 与 M5 两个任务的训练集 / 验证集 / 测试集。

NCF 划分：按学生时间顺序，最后一个正交互 -> 测试，倒数第二个 -> 验证，其余 -> 训练；
负样本从该学生未交互的课程中采样（1:4），且只从训练正样本之外采样。
M5 划分：按学生 ID 分组 70/15/15，统一时间截点（课程周期 60%），标准化只在训练集拟合。

输出到 ml/data/processed/：
- ncf_dataset.json：各类样本与统计
- mlp_dataset.npz：特征矩阵、标签与划分
- mlp_meta.json：截点、特征顺序、类别分布等元信息
"""

import json
from collections import defaultdict
from typing import Dict, List

import numpy as np

from ml.config import NEGATIVE_RATIO, PROCESSED_DIR, SEED
from ml.data.feature_engineering import (
    FEATURE_NAMES,
    fit_preprocessor,
    group_split_by_student,
    history_features,
    six_dim_features,
    transform,
)


def _load_raw() -> Dict:
    path = PROCESSED_DIR.parent / "raw" / "synthetic_edu.json"
    return json.loads(path.read_text(encoding="utf-8"))


def build_ncf_samples(raw: Dict, rng: np.random.Generator) -> Dict:
    course_category = {c["course_id"]: c["category"] for c in raw["courses"]}
    logs_by_student = defaultdict(list)
    for log in sorted(raw["logs"], key=lambda x: x["day"]):
        logs_by_student[log["student_id"]].append(log)

    positives = defaultdict(list)  # student -> [(course, day)]
    for item in raw["interactions"]:
        day = item["enroll_day"]
        positives[item["student_id"]].append((item["course_id"], day))
    for student_id in positives:
        positives[student_id].sort(key=lambda x: x[1])

    all_courses = [c["course_id"] for c in raw["courses"]]
    # 负采样概率 ~ 交互频次的 0.75 次方（NCF 论文采用的常用做法），
    # 让模型学习有区分度的负样本，而不是一味容易的冷门课程。
    frequency = np.array([sum(1 for items in positives.values() for c, _ in items if c == course)
                          for course in all_courses], dtype=np.float64)
    sampling_prob = (frequency + 1.0) ** 0.75
    sampling_prob = sampling_prob / sampling_prob.sum()
    splits = {"train": [], "val": [], "test": []}
    insufficient_users = 0
    for student_id, items in positives.items():
        if len(items) < 3:
            insufficient_users += 1
            train_pos, val_pos, test_pos = items, [], []
        else:
            train_pos, val_pos, test_pos = items[:-2], [items[-2]], [items[-1]]
        known = {c for c, _ in items}
        candidate_mask = np.array([course not in known for course in all_courses])
        candidates = [c for c in all_courses if c not in known]
        candidate_prob = sampling_prob[candidate_mask]
        candidate_prob = candidate_prob / candidate_prob.sum() if candidate_prob.sum() > 0 else None
        for split_name, pos_items in (("train", train_pos), ("val", val_pos), ("test", test_pos)):
            for course_id, cutoff in pos_items:
                history = history_features(logs_by_student[student_id], course_category, cutoff)
                splits[split_name].append({
                    "user_id": student_id, "course_id": course_id, "label": 1,
                    "history": history, "cutoff": cutoff,
                })
                n_neg = NEGATIVE_RATIO if split_name == "train" else NEGATIVE_RATIO
                if not candidates:
                    continue
                negatives = rng.choice(candidates, size=min(n_neg, len(candidates)), replace=False,
                                       p=candidate_prob)
                for neg_course in negatives:
                    splits[split_name].append({
                        "user_id": student_id, "course_id": int(neg_course), "label": 0,
                        "history": history, "cutoff": cutoff,
                    })
    stats = {name: {"total": len(rows), "positive": sum(r["label"] for r in rows)}
             for name, rows in splits.items()}
    return {"splits": splits, "stats": stats, "insufficient_users": insufficient_users,
            "n_courses": len(all_courses), "n_users": len(positives)}


def build_mlp_samples(raw: Dict) -> Dict:
    logs_by_course = defaultdict(list)
    for log in raw["logs"]:
        logs_by_course[(log["student_id"], log["course_id"])].append(log)
    assignments_by_course = defaultdict(list)
    for a in raw["assignments"]:
        assignments_by_course[(a["student_id"], a["course_id"])].append(a)
    submissions_by_course = defaultdict(list)
    for s in raw["submissions"]:
        submissions_by_course[(s["student_id"], s["course_id"])].append(s)
    chapter_count = {c["course_id"]: c["chapter_count"] for c in raw["courses"]}

    features, labels, student_ids, scores = [], [], [], []
    for outcome in raw["outcomes"]:
        key = (outcome["student_id"], outcome["course_id"])
        row = six_dim_features(
            logs_by_course[key], chapter_count[outcome["course_id"]],
            assignments_by_course[key], submissions_by_course[key], outcome["cutoff_day"])
        features.append([np.nan if row[name] is None else row[name] for name in FEATURE_NAMES])
        labels.append(outcome["level"])
        student_ids.append(outcome["student_id"])
        scores.append(outcome["total_score"])
    matrix = np.asarray(features, dtype=np.float64)
    split = group_split_by_student(student_ids, seed=SEED)
    preprocessor = fit_preprocessor(matrix[split["train"]])
    labels_arr = np.asarray(labels, dtype=np.int64)
    class_counts = {int(k): int(v) for k, v in zip(*np.unique(labels_arr, return_counts=True))}
    return {
        "matrix": matrix, "labels": labels_arr, "scores": np.asarray(scores),
        "student_ids": np.asarray(student_ids), "split": split,
        "preprocessor": preprocessor, "class_counts": class_counts,
    }


def main() -> None:
    rng = np.random.default_rng(SEED)
    raw = _load_raw()
    ncf = build_ncf_samples(raw, rng)
    (PROCESSED_DIR / "ncf_dataset.json").write_text(json.dumps(ncf), encoding="utf-8")

    mlp = build_mlp_samples(raw)
    np.savez_compressed(
        PROCESSED_DIR / "mlp_dataset.npz",
        X=mlp["matrix"], y=mlp["labels"], scores=mlp["scores"], student_ids=mlp["student_ids"],
        train=np.asarray(mlp["split"]["train"]), val=np.asarray(mlp["split"]["val"]),
        test=np.asarray(mlp["split"]["test"]),
    )
    meta = {
        "feature_names": FEATURE_NAMES, "preprocessor": mlp["preprocessor"],
        "class_counts": mlp["class_counts"],
        "split_sizes": {k: len(v) for k, v in mlp["split"].items()},
        "cutoff_ratio": 0.6,
    }
    (PROCESSED_DIR / "mlp_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("NCF splits:", ncf["stats"], "insufficient users:", ncf["insufficient_users"])
    print("MLP split sizes:", meta["split_sizes"], "classes:", mlp["class_counts"])


if __name__ == "__main__":
    main()
