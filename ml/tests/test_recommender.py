"""在线推荐/预测推理与离线模型的一致性测试。"""

import pytest

from ml.config import ARTIFACTS_DIR, N_CATEGORIES
from ml.inference.model_manager import ModelManager
from ml.inference.recommender import category_index_map, score_candidates, top_category_preference

needs_artifacts = pytest.mark.skipif(
    not (ARTIFACTS_DIR / "ncf_best.pth").exists(), reason="需要先完成模型训练")


@needs_artifacts
def test_score_candidates_matches_direct_forward():
    """在线打分必须与直接调用模型前向完全一致（同一特征处理函数）。"""
    import torch

    manager = ModelManager(device="cpu").load_all()
    student_id = int(next(iter(manager.mapping["user_id_to_index"])))
    candidates = [int(c) for c in list(manager.mapping["course_id_to_index"])[:8]]
    category = {c: i % N_CATEGORIES for i, c in enumerate(candidates)}
    logs = [{"course_id": candidates[0], "day": -float(i), "minutes": 12.0, "chapter_index": i}
            for i in range(20)]
    scores = score_candidates(manager, student_id, logs, category, candidates, cutoff_day=1.0)

    from ml.data.feature_engineering import history_features

    history = history_features(logs, category, 1.0)
    user = manager.mapping["user_id_to_index"][str(student_id)]
    item = [manager.mapping["course_id_to_index"][str(c)] for c in candidates]
    with torch.inference_mode():
        direct = torch.sigmoid(manager.ncf.model(
            torch.full((len(item),), user, dtype=torch.long),
            torch.tensor(item, dtype=torch.long),
            torch.tensor([history] * len(item), dtype=torch.float32))).numpy()
    for course_id, expected in zip(candidates, direct):
        assert scores[course_id] == pytest.approx(float(expected), abs=1e-6)


@needs_artifacts
def test_unknown_user_raises_key_error():
    manager = ModelManager(device="cpu").load_all()
    with pytest.raises(KeyError):
        score_candidates(manager, -12345, [], {}, [1], cutoff_day=1.0)


def test_category_index_map_is_stable():
    mapping = category_index_map([6, 3, 4, 1, 2, 5])
    assert mapping == {1: 0, 2: 1, 3: 2, 4: 3, 5: 4, 6: 5}
    assert category_index_map([6, 3]) == {3: 0, 6: 1}


def test_unknown_category_is_ignored_in_history():
    from ml.data.feature_engineering import history_features

    logs = [{"course_id": 1, "day": -1.0, "minutes": 10.0, "progress_delta": 0.2}]
    # 未知类别 (99) 不越界、不并入任何类别桶。
    features = history_features(logs, {1: 99}, cutoff=1.0)
    assert features[0] == 0.0


def test_top_category_preference():
    logs = [{"course_id": 1, "minutes": 5.0}, {"course_id": 2, "minutes": 30.0}]
    assert top_category_preference(logs, {1: 0, 2: 3}) == 3
    assert top_category_preference([], {}) == -1
