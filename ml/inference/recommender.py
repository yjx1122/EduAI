"""M3 智能课程推荐的模型推理部分（数据库查询在 backend 服务层完成）。

这里只负责：把近期学习行为转换为与训练完全一致的历史特征，并对候选课程打分。
"""

from typing import Dict, List, Sequence

import numpy as np
import torch

from ml.config import HISTORY_WINDOW, N_CATEGORIES
from ml.data.feature_engineering import history_features
from ml.inference.model_manager import ModelManager


def score_candidates(manager: ModelManager, student_id: int, logs: Sequence[Dict],
                     course_category: Dict[int, int], candidates: Sequence[int],
                     cutoff_day: float) -> Dict[int, float]:
    """用 NeuMF 对候选课程批量打分。logs 需为按时间升序的近期学习行为。"""
    user_index = manager.mapping["user_id_to_index"]
    course_index = manager.mapping["course_id_to_index"]
    user_key = str(int(student_id))
    if user_key not in user_index:
        raise KeyError("unknown user: %s" % student_id)

    history = history_features(logs, course_category, cutoff_day, HISTORY_WINDOW)
    mapped = [(c, course_index[str(c)]) for c in candidates if str(c) in course_index]
    if not mapped:
        return {}
    model = manager.ncf.model
    device = manager.device
    user_tensor = torch.full((len(mapped),), user_index[user_key], dtype=torch.long, device=device)
    item_tensor = torch.tensor([index for _, index in mapped], dtype=torch.long, device=device)
    history_tensor = torch.tensor([history] * len(mapped), dtype=torch.float32, device=device)
    with torch.inference_mode():
        logits = model(user_tensor, item_tensor, history_tensor)
        scores = torch.sigmoid(logits).cpu().numpy()
    return {course_id: float(score) for (course_id, _), score in zip(mapped, scores)}


def category_index_map(category_ids: Sequence[int], n_categories: int = N_CATEGORIES) -> Dict[int, int]:
    """把业务分类 ID 稳定映射到 0..n-1 的特征索引（按 ID 升序，不取模、不随机）。

    训练数据中的类别索引来自同一位置约定；超出类别数的分类不参与特征统计。
    """
    unique = sorted({int(c) for c in category_ids})
    return {category: index for index, category in enumerate(unique[:n_categories])}


def top_category_preference(logs: Sequence[Dict], course_category: Dict[int, int]) -> int:
    """按学习时长统计最偏好的课程类别（仅用于生成可读的推荐理由，不解释网络内部）。"""
    minutes: Dict[int, float] = {}
    for log in logs:
        category = course_category.get(log["course_id"], -1)
        if category >= 0:
            minutes[category] = minutes.get(category, 0.0) + float(log["minutes"])
    if not minutes:
        return -1
    return int(max(minutes.items(), key=lambda x: x[1])[0])


def mean_candidate_score(scores: List[float]) -> float:
    return round(float(np.mean(scores)), 4) if scores else 0.0
