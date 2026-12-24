"""把 V2 合成教育数据整理为 M5 成绩预测的多时间截点数据集。

- 直接复用 ml/data/feature_engineering.py 中的 six_dim_features（与在线推理同一函数）。
- 每个学生-课程组合在 20% / 40% / 60% / 80% 时间截点各生成一个快照样本。
- 按学生 ID 分组划分 70/15/15，同一学生的所有课程与快照只属于一个分区。
- 独立确认集：不同种子重新生成，学生 ID 命名空间隔离，不参与训练与选择。
- 标准化参数只在主实验训练集（60% 主截点）拟合。

输出到 ml/data/generated_v2/processed/：
- mlp_v2_dataset.npz / mlp_v2_meta.json（主实验）
- confirmation_v2.npz / confirmation_v2_meta.json（独立确认集）
- split_manifest.json（真实划分清单与 SHA256）
"""

import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Dict, List

import numpy as np

from ml.data.feature_engineering import FEATURE_NAMES, fit_preprocessor, group_split_by_student, six_dim_features

OUT_DIR = Path(__file__).resolve().parent / "generated_v2" / "processed"
MAIN_CUTOFF = 0.6
SNAPSHOT_RATIOS = (0.2, 0.4, 0.6, 0.8)
CONFIRM_SEED = 20261219
CONFIRM_STUDENTS = 600
CONFIRM_USER_ID_BASE = 900000 + 500000


def _index(raw: Dict) -> Dict:
    logs_by_course = defaultdict(list)
    for log in raw["logs"]:
        logs_by_course[(log["student_id"], log["course_id"])].append(log)
    assignments_by_course = defaultdict(list)
    for row in raw["assignments"]:
        assignments_by_course[(row["student_id"], row["course_id"])].append(row)
    submissions_by_course = defaultdict(list)
    for row in raw["submissions"]:
        submissions_by_course[(row["student_id"], row["course_id"])].append(row)
    chapter_count = {c["course_id"]: c["chapter_count"] for c in raw["courses"]}
    return {"logs": logs_by_course, "assignments": assignments_by_course,
            "submissions": submissions_by_course, "chapter_count": chapter_count}


def build_rows(raw: Dict) -> Dict:
    """为每个 outcome 快照计算六维特征（严格使用截点前事件，章节完成数来自真实过程）。"""
    index = _index(raw)
    rows, labels, students, scores, ratios, course_ids = [], [], [], [], [], []
    for outcome in raw["outcomes"]:
        key = (outcome["student_id"], outcome["course_id"])
        logs = [log for log in index["logs"].get(key, []) if log["day"] < outcome["cutoff_day"]]
        features = six_dim_features(
            logs, index["chapter_count"][outcome["course_id"]],
            index["assignments"].get(key, []), index["submissions"].get(key, []),
            outcome["cutoff_day"], completed_chapters=outcome["completed_chapters_at_cutoff"])
        rows.append([np.nan if features[name] is None else features[name] for name in FEATURE_NAMES])
        labels.append(outcome["level"])
        students.append(outcome["student_id"])
        scores.append(outcome["total_score"])
        ratios.append(outcome["cutoff_ratio"])
        course_ids.append(outcome["course_id"])
    return {"X": np.asarray(rows, dtype=np.float64), "y": np.asarray(labels, dtype=np.int64),
            "scores": np.asarray(scores), "students": np.asarray(students),
            "ratios": np.asarray(ratios), "course_ids": np.asarray(course_ids)}


def _fingerprint(array: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(array).tobytes()).hexdigest()


def main() -> None:
    from ml.data.generate_education_v2 import generate_v2

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    raw = json.loads((Path(__file__).resolve().parent / "generated_v2" / "synthetic_edu_v2.json")
                     .read_text(encoding="utf-8"))
    main = build_rows(raw)
    split = group_split_by_student(main["students"], seed=3407)

    # 标准化参数只用主截点 60% 的训练集拟合，其他截点复用同一参数。
    train_mask = np.zeros(len(main["y"]), dtype=bool)
    train_mask[split["train"]] = True
    fit_mask = train_mask & (main["ratios"] == MAIN_CUTOFF)
    preprocessor = fit_preprocessor(main["X"][fit_mask])

    np.savez_compressed(OUT_DIR / "mlp_v2_dataset.npz", X=main["X"], y=main["y"], scores=main["scores"],
                        student_ids=main["students"], cutoff_ratio=main["ratios"],
                        course_ids=main["course_ids"],
                        train=np.asarray(split["train"]), val=np.asarray(split["val"]),
                        test=np.asarray(split["test"]))
    meta = {
        "data_tag": "SYNTHETIC_EDUCATIONAL_DATA_V2", "main_cutoff": MAIN_CUTOFF,
        "snapshot_ratios": list(SNAPSHOT_RATIOS), "feature_names": FEATURE_NAMES,
        "preprocessor": preprocessor, "preprocessor_fit_on": "train students @ 60% cutoff",
        "class_counts": {str(int(k)): int(v) for k, v in zip(*np.unique(main["y"], return_counts=True))},
        "split_sizes": {k: len(v) for k, v in split.items()},
        "split_students": {k: len({int(main["students"][i]) for i in v}) for k, v in split.items()},
    }
    (OUT_DIR / "mlp_v2_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    # 独立确认集：不同种子、不同学生 ID 段，完全隔离。
    confirmation_raw = generate_v2(seed=CONFIRM_SEED, n_students=CONFIRM_STUDENTS,
                                   user_id_base=CONFIRM_USER_ID_BASE)
    confirmation = build_rows(confirmation_raw)
    assert not set(confirmation["students"].tolist()) & set(main["students"].tolist()), \
        "确认集学生必须与主实验学生完全隔离"
    np.savez_compressed(OUT_DIR / "confirmation_v2.npz", X=confirmation["X"], y=confirmation["y"],
                        scores=confirmation["scores"], student_ids=confirmation["students"],
                        cutoff_ratio=confirmation["ratios"], course_ids=confirmation["course_ids"])
    (OUT_DIR / "confirmation_v2_meta.json").write_text(json.dumps({
        "seed": CONFIRM_SEED, "n_students": CONFIRM_STUDENTS, "user_id_base": CONFIRM_USER_ID_BASE,
        "n_samples": int(len(confirmation["y"])),
        "generation_config_sha256": hashlib.sha256(json.dumps(
            confirmation_raw["config"], sort_keys=True).encode()).hexdigest(),
        "X_sha256": _fingerprint(np.nan_to_num(confirmation["X"])),
        "y_sha256": _fingerprint(confirmation["y"]),
        "note": "确认集在模型选择前固定生成；不参与训练、预处理拟合与超参数选择。",
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    manifest = {}
    for name in ("train", "val", "test"):
        students = np.sort(np.unique(main["students"][split[name]]).astype(np.int64))
        manifest[name] = {"n_samples": len(split[name]), "n_students": int(students.size),
                          "student_ids_sha256": _fingerprint(students)}
    manifest["X_sha256"] = _fingerprint(np.nan_to_num(main["X"]))
    manifest["y_sha256"] = _fingerprint(main["y"])
    manifest["preprocessor_sha256"] = hashlib.sha256(
        json.dumps(preprocessor, sort_keys=True).encode()).hexdigest()
    (OUT_DIR / "split_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                                encoding="utf-8")
    print("samples=%d splits=%s classes=%s" % (len(main["y"]), meta["split_sizes"], meta["class_counts"]))
    print("confirmation samples:", len(confirmation["y"]))


if __name__ == "__main__":
    main()
