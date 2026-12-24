"""推理层测试：模型加载失败隔离、ID 映射、固定输入一致性、学习建议判定表。"""

import itertools

import pytest
import torch

from ml.config import ARTIFACTS_DIR
from ml.inference.model_manager import ModelManager
from ml.inference.predictor import evaluate_conditions, generate_learning_advice, predict_level

ARTIFACTS_EXIST = (ARTIFACTS_DIR / "ncf_best.pth").exists() and (ARTIFACTS_DIR / "mlp_best.pth").exists()
needs_artifacts = pytest.mark.skipif(not ARTIFACTS_EXIST, reason="需要先完成模型训练")


@needs_artifacts
def test_manager_loads_both_models_on_cpu():
    manager = ModelManager(device="cpu").load_all()
    assert manager.ncf_ready and manager.mlp_ready
    assert manager.ncf.device == "cpu"


def test_missing_artifacts_do_not_crash(tmp_path):
    manager = ModelManager(artifacts_dir=tmp_path, device="cpu").load_all()
    assert not manager.ncf_ready and not manager.mlp_ready
    assert manager.ncf.status == "not_found"


def test_corrupt_ncf_does_not_affect_mlp(tmp_path):
    if not ARTIFACTS_EXIST:
        pytest.skip("需要先完成模型训练")
    for name in ("mlp_best.pth", "model_config.json", "scaler.json", "id_mapping.json"):
        (tmp_path / name).write_bytes((ARTIFACTS_DIR / name).read_bytes())
    (tmp_path / "ncf_best.pth").write_bytes(b"corrupt")
    manager = ModelManager(artifacts_dir=tmp_path, device="cpu").load_all()
    assert manager.ncf.status == "load_failed"
    assert manager.mlp_ready


@needs_artifacts
def test_repeated_prediction_is_identical():
    manager = ModelManager(device="cpu").load_all()
    features = {
        "total_effective_minutes": 300.0, "recent_7d_minutes": 80.0,
        "completed_chapter_ratio": 0.5, "active_days_14d": 5.0,
        "assignment_submission_rate": 0.75, "graded_assignment_mean_score": 0.6,
    }
    first = predict_level(manager, features)
    second = predict_level(manager, features)
    assert first["probabilities"] == second["probabilities"]
    assert abs(sum(first["probabilities_raw"]) - 1.0) < 1e-5
    assert first["level"] == second["level"]


def test_advice_conditions_table_all_16_combinations():
    """C1-C4 全组合：触发的动作必须与条件一一对应。"""
    seen = set()
    for c1, c2, c3, c4 in itertools.product([False, True], repeat=4):
        features = {
            "completed_chapter_ratio": 0.4 if c1 else 0.6,
            "recent_7d_minutes": 30.0 if c2 else 120.0,
            "graded_assignment_mean_score": 0.5 if c3 else 0.8,
        }
        confidence = 0.4 if c4 else 0.7
        conditions = evaluate_conditions(features, confidence)
        assert conditions == {
            "C1_chapter_ratio_low": c1, "C2_weekly_minutes_low": c2,
            "C3_homework_score_low": c3, "C4_confidence_low": c4,
        }
        result = generate_learning_advice(features, confidence)
        assert len(result["advice"]) >= 1
        seen.add((c1, c2, c3, c4))
    assert len(seen) == 16


def test_advice_actions_map_to_conditions():
    features = {"completed_chapter_ratio": 0.2, "recent_7d_minutes": 10.0,
                "graded_assignment_mean_score": 0.3}
    result = generate_learning_advice(features, confidence=0.2)
    assert set(result["triggered"]) == {
        "C1_chapter_ratio_low", "C2_weekly_minutes_low", "C3_homework_score_low", "C4_confidence_low"}
    assert any(a.startswith("A1") for a in result["advice"])
    assert any(a.startswith("A2") for a in result["advice"])
    assert any(a.startswith("A3") for a in result["advice"])
    assert any(a.startswith("A4") for a in result["advice"])


def test_missing_homework_score_is_not_low():
    features = {"completed_chapter_ratio": 0.8, "recent_7d_minutes": 200.0,
                "graded_assignment_mean_score": None}
    conditions = evaluate_conditions(features, confidence=0.9)
    assert conditions["C3_homework_score_low"] is False
    result = generate_learning_advice(features, 0.9)
    assert result["homework_missing"] is True


def test_boundary_values():
    """边界值：0.49/0.5/0.51、59/60/61、0.59/0.6/0.61。"""
    def flags(ratio, minutes, homework, confidence):
        return evaluate_conditions(
            {"completed_chapter_ratio": ratio, "recent_7d_minutes": minutes,
             "graded_assignment_mean_score": homework}, confidence)

    assert flags(0.49, 59, 0.59, 0.49) == {
        "C1_chapter_ratio_low": True, "C2_weekly_minutes_low": True,
        "C3_homework_score_low": True, "C4_confidence_low": True}
    assert flags(0.50, 60, 0.60, 0.50) == {
        "C1_chapter_ratio_low": False, "C2_weekly_minutes_low": False,
        "C3_homework_score_low": False, "C4_confidence_low": False}
    assert flags(0.51, 61, 0.61, 0.51) == {
        "C1_chapter_ratio_low": False, "C2_weekly_minutes_low": False,
        "C3_homework_score_low": False, "C4_confidence_low": False}
