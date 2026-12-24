"""数据测试：无重叠划分、时间截点、负采样、标准化拟合范围、标签隔离、ID 映射、缺失值。"""

import json

import numpy as np
import pytest

from ml.config import N_CATEGORIES, PROCESSED_DIR, RAW_DIR
from ml.data.feature_engineering import (
    FEATURE_NAMES,
    build_id_mapping,
    fit_preprocessor,
    group_split_by_student,
    six_dim_features,
    transform,
)

RAW_FILE = RAW_DIR / "synthetic_edu.json"
NCF_FILE = PROCESSED_DIR / "ncf_dataset.json"
MLP_FILE = PROCESSED_DIR / "mlp_dataset.npz"
MLP_META = PROCESSED_DIR / "mlp_meta.json"

pytestmark = pytest.mark.skipif(
    not (RAW_FILE.exists() and NCF_FILE.exists() and MLP_FILE.exists()),
    reason="需要先运行 ml.data.generate_demo_data 与 ml.data.prepare_dataset")


@pytest.fixture(scope="module")
def raw():
    return json.loads(RAW_FILE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def ncf():
    return json.loads(NCF_FILE.read_text(encoding="utf-8"))


def test_data_is_synthetic_and_labelled(raw):
    assert raw["tag"] == "SYNTHETIC_EDUCATIONAL_DATA"
    assert raw["seed"] == 3407


def test_business_ids_are_in_training_space(raw):
    import sqlite3
    from ml.config import BUSINESS_DB

    connection = sqlite3.connect("file:%s?mode=ro" % BUSINESS_DB.as_posix(), uri=True)
    try:
        business_students = {r[0] for r in connection.execute("SELECT id FROM users WHERE role='student'")}
        business_courses = {r[0] for r in connection.execute("SELECT id FROM courses")}
    finally:
        connection.close()
    trained_students = {s["student_id"] for s in raw["students"]}
    trained_courses = {c["course_id"] for c in raw["courses"]}
    assert business_students <= trained_students
    assert business_courses <= trained_courses


def test_ncf_splits_have_no_target_leakage(ncf):
    """NCF 按时间顺序划分：同一用户可出现在多个集合，但目标正交互不得跨集合重复。"""
    splits = ncf["splits"]
    targets = {name: {(row["user_id"], row["course_id"]) for row in rows if row["label"] == 1}
               for name, rows in splits.items()}
    assert targets["train"] & targets["val"] == set()
    assert targets["train"] & targets["test"] == set()
    assert targets["val"] & targets["test"] == set()
    # 每个用户最多一个验证目标与一个测试目标。
    for name in ("val", "test"):
        users = [u for u, _ in targets[name]]
        assert len(users) == len(set(users))


def test_negative_sampling_has_no_positive_conflict(ncf):
    positives = {}
    for row in ncf["splits"]["train"]:
        if row["label"] == 1:
            positives.setdefault(row["user_id"], set()).add(row["course_id"])
    for row in ncf["splits"]["train"]:
        if row["label"] == 0:
            assert row["course_id"] not in positives.get(row["user_id"], set())
    negative_ratio = (
        sum(1 for r in ncf["splits"]["train"] if r["label"] == 0)
        / sum(1 for r in ncf["splits"]["train"] if r["label"] == 1))
    assert 3.0 <= negative_ratio <= 5.0  # 目标 1:4


def test_history_features_only_use_past_events(raw):
    logs = sorted(raw["logs"], key=lambda x: x["day"])
    from ml.data.feature_engineering import history_features

    category = {c["course_id"]: c["category"] for c in raw["courses"]}
    cutoff = logs[len(logs) // 2]["day"]
    full = history_features(logs, category, cutoff)
    truncated = history_features([l for l in logs if l["day"] < cutoff], category, cutoff)
    assert full == truncated


def test_six_dim_features_respect_cutoff(raw):
    from collections import defaultdict

    logs = raw["logs"]
    cutoff = 30.0
    course_logs = [l for l in logs if l["day"] < cutoff][:40]
    result = six_dim_features(course_logs, 8, [], [], cutoff)
    later = [dict(l, minutes=1000.0) for l in logs if l["day"] >= cutoff][:40]
    result_with_future = six_dim_features(course_logs + later, 8, [], [], cutoff)
    assert result == result_with_future
    assert result["total_effective_minutes"] == result_with_future["total_effective_minutes"]


def test_mlp_split_is_grouped_by_student():
    data = np.load(MLP_FILE)
    student_ids = data["student_ids"]
    train = {int(s) for s in student_ids[data["train"]]}
    val = {int(s) for s in student_ids[data["val"]]}
    test = {int(s) for s in student_ids[data["test"]]}
    assert train & val == set()
    assert train & test == set()
    assert val & test == set()


def test_scaler_fitted_on_train_only():
    data = np.load(MLP_FILE)
    meta = json.loads(MLP_META.read_text(encoding="utf-8"))
    train_matrix = data["X"][data["train"]]
    expected = fit_preprocessor(train_matrix)
    assert np.allclose(meta["preprocessor"]["mean"], expected["mean"])
    assert np.allclose(meta["preprocessor"]["std"], expected["std"])
    # 验证集/测试集不参与拟合：它们的均值与训练集均值不同。
    assert not np.allclose(data["X"][data["test"]].mean(axis=0, where=~np.isnan(data["X"][data["test"]])),
                           expected["mean"], atol=1e-4)


def test_no_final_score_in_features():
    meta = json.loads(MLP_META.read_text(encoding="utf-8"))
    assert meta["feature_names"] == FEATURE_NAMES
    forbidden = {"final_score", "total_score", "level", "grade_level"}
    assert not forbidden & set(meta["feature_names"])


def test_id_mapping_is_stable_and_non_contiguous():
    mapping = build_id_mapping([7, 3, 900001], [10, 2, 800005])
    assert mapping["user_id_to_index"] == {"3": 0, "7": 1, "900001": 2}
    assert set(mapping["course_id_to_index"]) == {"2", "10", "800005"}


def test_missing_values_are_imputed_not_zero():
    matrix = np.array([[1.0, np.nan], [3.0, 4.0], [5.0, 6.0]])
    pre = fit_preprocessor(matrix)
    assert pre["impute_median"][1] == 5.0  # 中位数 (4+6)/2
    transformed = transform(matrix, pre)
    assert not np.isnan(transformed).any()
    # 缺失值被填补为中位数后再标准化，即该列标准化后的 0。
    assert abs(transformed[0, 1]) < 1e-6


def test_group_split_keeps_groups_together():
    student_ids = [1] * 3 + [2] * 2 + [3] * 4 + [4] * 1 + [5] * 2
    split = group_split_by_student(student_ids)
    groups = {name: {student_ids[i] for i in indices} for name, indices in split.items()}
    assert groups["train"] & groups["test"] == set()
    assert sum(len(v) for v in split.values()) == len(student_ids)
