"""M5 学习成绩预测的模型推理与学习建议判定（数据库查询在 backend 服务层完成）。"""

from typing import Dict, List, Optional, Sequence

import numpy as np
import torch

from ml.config import GRADE_LEVEL_NAMES
from ml.data.feature_engineering import FEATURE_NAMES, transform
from ml.inference.model_manager import ModelManager

# C1 章节完成率 < 0.5；C2 近 7 天有效学习 < 60 分钟（即周均口径）；C3 已批改作业均分 < 0.6；C4 置信度 < 0.5
ADVICE_CODES = {
    "C1_chapter_ratio_low": "章节完成率低于 50%",
    "C2_weekly_minutes_low": "近 7 天有效学习不足 60 分钟",
    "C3_homework_score_low": "已批改作业平均得分率低于 60%",
    "C4_confidence_low": "预测置信度低于 0.5",
}
ADVICE_ACTIONS = {
    "C1_chapter_ratio_low": "A1：优先完成尚未学习的章节，按目录顺序推进。",
    "C2_weekly_minutes_low": "A2：适当增加每周有效学习时间，保持稳定学习节奏。",
    "C3_homework_score_low": "A3：复习低分作业涉及的知识点并重新练习。",
    "C4_confidence_low": "A4：预测结果仅供参考，建议继续积累学习记录后再预测。",
}


def build_feature_vector(features: Dict[str, Optional[float]]) -> List[float]:
    """按训练时固定的特征顺序组装 6 维向量，缺失值保留 NaN 交由训练集参数填补。"""
    return [np.nan if features.get(name) is None else float(features[name]) for name in FEATURE_NAMES]


def predict_level(manager: ModelManager, features: Dict[str, Optional[float]]) -> Dict:
    """执行 MLP 前向，返回四类概率、预测等级与置信度。"""
    vector = np.asarray([build_feature_vector(features)], dtype=np.float64)
    scaled = transform(vector, manager.scaler)
    model = manager.mlp.model
    with torch.inference_mode():
        logits = model(torch.tensor(scaled, dtype=torch.float32, device=manager.device))
        probabilities = torch.softmax(logits, dim=-1).cpu().numpy()[0]
    label = int(probabilities.argmax())
    return {
        "level": label,
        "level_label": GRADE_LEVEL_NAMES[label],
        "confidence": round(float(probabilities[label]), 4),
        "probabilities": {
            GRADE_LEVEL_NAMES[i]: round(float(probabilities[i]), 4) for i in range(len(probabilities))
        },
        "probabilities_raw": [float(p) for p in probabilities],
    }


def evaluate_conditions(features: Dict[str, Optional[float]], confidence: float) -> Dict[str, bool]:
    """四项判定条件。作业均分缺失（None）时不判定 C3 为真。"""
    chapter_ratio = features.get("completed_chapter_ratio") or 0.0
    weekly_minutes = features.get("recent_7d_minutes")
    homework = features.get("graded_assignment_mean_score")
    return {
        "C1_chapter_ratio_low": chapter_ratio < 0.5,
        "C2_weekly_minutes_low": weekly_minutes is not None and weekly_minutes < 60,
        "C3_homework_score_low": homework is not None and homework < 0.6,
        "C4_confidence_low": confidence < 0.5,
    }


def generate_learning_advice(features: Dict[str, Optional[float]], confidence: float) -> Dict:
    """根据四项条件（16 种组合全覆盖）生成学习建议。

    返回触发的条件、对应的建议动作，以及永远附带的“仅供参考”说明。
    """
    conditions = evaluate_conditions(features, confidence)
    triggered = [code for code, hit in conditions.items() if hit]
    actions = [ADVICE_ACTIONS[code] for code in triggered]
    # C4 的“仅供参考”提示无论是否触发都保留，避免用户误把模型概率当作真实成绩。
    if "A4：预测结果仅供参考，建议继续积累学习记录后再预测。" not in actions:
        actions.append("预测结果仅供参考，不代表正式成绩。")
    return {
        "conditions": conditions,
        "triggered": triggered,
        "advice": actions,
        "homework_missing": features.get("graded_assignment_mean_score") is None,
    }
