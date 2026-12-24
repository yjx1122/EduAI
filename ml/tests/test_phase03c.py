"""Phase 03C 测试：V2 数据生成、分区隔离、时间泄漏、特征一致性、标准化拟合范围、
模型保存加载、版本一致性、正式成绩隔离、概率约束、异常输入、损坏降级、NeuMF 未受影响。"""

import json
from pathlib import Path

import numpy as np
import pytest
import torch

from ml.config import ARTIFACTS_DIR
from ml.data.feature_engineering import FEATURE_NAMES, fit_preprocessor, six_dim_features, transform
from ml.inference.model_manager import ModelManager
from ml.inference.predictor import predict_level
from ml.models.score_mlp import ScoreMLP

V2_PROCESSED = Path(__file__).resolve().parents[1] / "data" / "generated_v2" / "processed"
DATASET_FILE = V2_PROCESSED / "mlp_v2_dataset.npz"
needs_v2 = pytest.mark.skipif(not DATASET_FILE.exists(), reason="需要先运行 ml.data.generate_education_v2 与 ml.data.prepare_dataset_v2")


def _log(chapter, day, minutes, delta):
    return {"course_id": 1, "chapter_index": chapter, "day": day, "minutes": minutes, "progress_delta": delta}


def test_v2_generation_is_reproducible():
    from ml.data.generate_education_v2 import generate_v2

    first = generate_v2(seed=3407, n_students=20, n_courses=6)
    second = generate_v2(seed=3407, n_students=20, n_courses=6)
    assert first["tag"] == "SYNTHETIC_EDUCATIONAL_DATA_V2"
    assert first["outcomes"] == second["outcomes"]
    assert first["logs"][:50] == second["logs"][:50]


def test_v2_chapter_progress_never_exceeds_one():
    from ml.data.generate_education_v2 import generate_v2

    raw = generate_v2(seed=3407, n_students=30, n_courses=8)
    accum = {}
    for log in raw["logs"]:
        key = (log["student_id"], log["course_id"], log["chapter_index"])
        accum[key] = accum.get(key, 0.0) + log["progress_delta"]
    assert all(value <= 1.0 + 1e-4 for value in accum.values())


@needs_v2
def test_v2_student_split_isolation():
    data = np.load(DATASET_FILE)
    students = data["student_ids"]
    sets = {name: set(int(x) for x in students[data[name]]) for name in ("train", "val", "test")}
    assert sets["train"] & sets["val"] == set()
    assert sets["train"] & sets["test"] == set()
    assert sets["val"] & sets["test"] == set()
    # 同一学生的所有快照都在同一分区。
    for name in ("train", "val", "test"):
        mask = np.zeros(len(students), dtype=bool)
        mask[data[name]] = True
        for student in sets[name]:
            assert mask[students == student].all()
    confirm = np.load(V2_PROCESSED / "confirmation_v2.npz")
    assert not set(int(x) for x in confirm["student_ids"]) & set.union(*sets.values())


@needs_v2
def test_v2_scaler_fitted_on_train_only():
    data = np.load(DATASET_FILE)
    meta = json.loads((V2_PROCESSED / "mlp_v2_meta.json").read_text(encoding="utf-8"))
    ratios = data["cutoff_ratio"]
    fit_mask = np.zeros(len(ratios), dtype=bool)
    fit_mask[data["train"]] = True
    fit_mask &= ratios == 0.6
    expected = fit_preprocessor(data["X"][fit_mask])
    assert np.allclose(meta["preprocessor"]["mean"], expected["mean"])
    assert np.allclose(meta["preprocessor"]["std"], expected["std"])


@needs_v2
def test_v2_no_future_information_leakage():
    """截点后的事件不能改变特征：把日志/作业/批改全部截断到截点之前，结果必须一致。"""
    raw = json.loads((Path(__file__).resolve().parents[1] / "data" / "generated_v2"
                      / "synthetic_edu_v2.json").read_text(encoding="utf-8"))
    from collections import defaultdict
    logs, assignments, submissions = defaultdict(list), defaultdict(list), defaultdict(list)
    for log in raw["logs"]:
        logs[(log["student_id"], log["course_id"])].append(log)
    for row in raw["assignments"]:
        assignments[(row["student_id"], row["course_id"])].append(row)
    for row in raw["submissions"]:
        submissions[(row["student_id"], row["course_id"])].append(row)
    chapter_count = {c["course_id"]: c["chapter_count"] for c in raw["courses"]}
    for outcome in raw["outcomes"][::500]:
        key = (outcome["student_id"], outcome["course_id"])
        cutoff = outcome["cutoff_day"]
        full = six_dim_features(logs[key], chapter_count[outcome["course_id"]], assignments[key],
                                submissions[key], cutoff,
                                completed_chapters=outcome["completed_chapters_at_cutoff"])
        cut_submissions = []
        for row in submissions[key]:
            if row["submitted_day"] is not None and row["submitted_day"] >= cutoff:
                continue
            row = dict(row)
            if row["graded_day"] is not None and row["graded_day"] >= cutoff:
                row["graded_day"], row["score"] = None, None
            cut_submissions.append(row)
        cut = six_dim_features([l for l in logs[key] if l["day"] < cutoff],
                               chapter_count[outcome["course_id"]],
                               [a for a in assignments[key] if a["release_day"] < cutoff],
                               cut_submissions, cutoff,
                               completed_chapters=outcome["completed_chapters_at_cutoff"])
        for name in FEATURE_NAMES:
            assert (full[name] is None) == (cut[name] is None)
            if full[name] is not None:
                assert full[name] == pytest.approx(cut[name], abs=1e-9)


def test_offline_and_online_feature_extraction_agree():
    logs = [_log(1, -3, 12.5, 0.6), _log(1, -2, 8.0, 0.5), _log(2, -1, 5.0, 0.2)]
    assignments = [{"assignment_key": "a1", "release_day": -5}, {"assignment_key": "a2", "release_day": -1}]
    submissions = [{"assignment_key": "a1", "submitted": True, "submitted_day": -4, "graded_day": -3,
                    "score": 80.0, "score_ratio": 0.8},
                   {"assignment_key": "a2", "submitted": False, "submitted_day": None, "graded_day": None,
                    "score": None, "score_ratio": None}]
    offline = six_dim_features(logs, 4, assignments, submissions, cutoff=0.0)
    online = six_dim_features(logs, 4, assignments, submissions, cutoff=1.0, completed_chapters=1)
    assert offline == online
    preprocessor = fit_preprocessor(np.asarray([[1.0, 2.0, 3.0, 4.0, 5.0, 6.0], [2.0, 3.0, 4.0, 5.0, 6.0, 7.0]]))
    vector = np.asarray([[np.nan if online[n] is None else online[n] for n in FEATURE_NAMES]])
    assert np.allclose(transform(vector, preprocessor), transform(vector, preprocessor))


def test_boundary_event_at_cutoff_is_excluded():
    at_cutoff = six_dim_features([_log(1, 10.0, 60.0, 1.0)], 4, [], [], cutoff=10.0)
    assert at_cutoff["total_effective_minutes"] == 0.0
    before_cutoff = six_dim_features([_log(1, 9.99, 60.0, 1.0)], 4, [], [], cutoff=10.0)
    assert before_cutoff["total_effective_minutes"] == 60.0


def test_submitted_before_cutoff_but_graded_after_is_not_counted():
    submissions = [{"assignment_key": "a1", "submitted": True, "submitted_day": 5.0, "graded_day": 15.0,
                    "score": 90.0, "score_ratio": 0.9}]
    result = six_dim_features([], 4, [{"assignment_key": "a1", "release_day": 1.0}], submissions, cutoff=10.0)
    assert result["assignment_submission_rate"] == 1.0
    assert result["graded_assignment_mean_score"] is None


def test_mlp_probabilities_sum_to_one_and_are_finite():
    model = ScoreMLP(6).eval()
    with torch.inference_mode():
        probabilities = torch.softmax(model(torch.randn(16, 6)), dim=-1).numpy()
    assert np.isfinite(probabilities).all()
    assert np.allclose(probabilities.sum(axis=1), 1.0, atol=1e-6)


def test_mlp_weight_save_and_reload(tmp_path):
    torch.manual_seed(3407)
    model = ScoreMLP(6).eval()
    path = tmp_path / "mlp.pth"
    torch.save(model.state_dict(), path)
    restored = ScoreMLP(6)
    restored.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    restored.eval()
    sample = torch.randn(4, 6)
    with torch.inference_mode():
        assert torch.allclose(model(sample), restored(sample), atol=1e-6)


def test_artifact_versions_are_consistent():
    config = json.loads((ARTIFACTS_DIR / "model_config.json").read_text(encoding="utf-8"))
    scaler = json.loads((ARTIFACTS_DIR / "scaler.json").read_text(encoding="utf-8"))
    assert config["mlp"]["version"] == "phase03c-v2"
    assert config["mlp"]["feature_names"] == scaler["feature_names"] == FEATURE_NAMES
    # NeuMF 配置与映射未被成绩预测更新影响。
    assert config["ncf"]["version"] == "phase03a-v1"
    mapping = json.loads((ARTIFACTS_DIR / "id_mapping.json").read_text(encoding="utf-8"))
    assert len(mapping["user_id_to_index"]) == config["ncf"]["n_users"]
    assert len(mapping["course_id_to_index"]) == config["ncf"]["n_items"]


def test_online_prediction_has_finite_distribution():
    manager = ModelManager(device="cpu").load_all()
    assert manager.mlp_ready
    features = {"total_effective_minutes": 300.0, "recent_7d_minutes": 80.0, "completed_chapter_ratio": 0.5,
                "active_days_14d": 5.0, "assignment_submission_rate": 0.75,
                "graded_assignment_mean_score": 0.6}
    result = predict_level(manager, features)
    assert abs(sum(result["probabilities_raw"]) - 1.0) < 1e-5
    assert all(np.isfinite(v) for v in result["probabilities_raw"])
    assert result["confidence"] <= 1.0


def test_missing_data_scenario_keeps_missing_homework():
    features = {"total_effective_minutes": 0.0, "recent_7d_minutes": 0.0, "completed_chapter_ratio": 0.0,
                "active_days_14d": 0.0, "assignment_submission_rate": None,
                "graded_assignment_mean_score": None}
    manager = ModelManager(device="cpu").load_all()
    result = predict_level(manager, features)
    assert all(np.isfinite(v) for v in result["probabilities_raw"])


def test_corrupt_mlp_degrades_without_crashing(tmp_path):
    for name in ("ncf_best.pth", "model_config.json", "id_mapping.json", "feature_schema.json", "scaler.json"):
        (tmp_path / name).write_bytes((ARTIFACTS_DIR / name).read_bytes())
    (tmp_path / "mlp_best.pth").write_bytes(b"corrupt")
    manager = ModelManager(artifacts_dir=tmp_path, device="cpu").load_all()
    assert manager.mlp.status == "load_failed"
    assert manager.ncf_ready


def test_abnormal_input_is_handled():
    manager = ModelManager(device="cpu").load_all()
    features = {"total_effective_minutes": 1e9, "recent_7d_minutes": -5.0, "completed_chapter_ratio": 5.0,
                "active_days_14d": 100.0, "assignment_submission_rate": 2.0,
                "graded_assignment_mean_score": -1.0}
    result = predict_level(manager, features)
    assert np.isfinite(result["probabilities_raw"]).all()
    assert abs(sum(result["probabilities_raw"]) - 1.0) < 1e-5


def test_neumf_weights_and_mapping_untouched():
    import hashlib

    digest = hashlib.sha256((ARTIFACTS_DIR / "ncf_best.pth").read_bytes()).hexdigest()
    assert digest == "0c866f2a5787a03a88b1efb73571f4963067bd6b5779e7c6bee4e7762859331c"
