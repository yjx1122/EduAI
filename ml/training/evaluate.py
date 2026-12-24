"""评估指标：推荐（Recall@K / NDCG@K）与分类（Accuracy / F1 / 混淆矩阵）。"""

import math
from typing import Dict, List, Sequence

import numpy as np


def recall_at_k(ranked: Sequence[int], targets: Sequence[int], k: int) -> float:
    hits = len(set(ranked[:k]) & set(targets))
    return hits / len(set(targets)) if targets else 0.0


def ndcg_at_k(ranked: Sequence[int], targets: Sequence[int], k: int) -> float:
    target_set = set(targets)
    dcg = sum(1.0 / math.log2(i + 2) for i, item in enumerate(ranked[:k]) if item in target_set)
    ideal = sum(1.0 / math.log2(i + 2) for i in range(min(len(target_set), k)))
    return dcg / ideal if ideal > 0 else 0.0


def ranking_metrics(rankings: Dict[int, List[int]], targets: Dict[int, List[int]],
                    k_values: Sequence[int] = (5, 10)) -> Dict[str, float]:
    result = {}
    users = [u for u in targets if targets[u]]
    for k in k_values:
        recalls = [recall_at_k(rankings.get(u, []), targets[u], k) for u in users]
        ndcgs = [ndcg_at_k(rankings.get(u, []), targets[u], k) for u in users]
        result["Recall@%d" % k] = round(float(np.mean(recalls)) if recalls else 0.0, 4)
        result["NDCG@%d" % k] = round(float(np.mean(ndcgs)) if ndcgs else 0.0, 4)
    result["n_users"] = len(users)
    return result


def classification_metrics(y_true: np.ndarray, y_pred: np.ndarray,
                           n_classes: int = 4) -> Dict:
    from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score,
                                 precision_score, recall_score)

    per_class_f1 = f1_score(y_true, y_pred, labels=list(range(n_classes)),
                           average=None, zero_division=0)
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "weighted_f1": round(float(f1_score(y_true, y_pred, average="weighted", zero_division=0)), 4),
        "macro_precision": round(float(precision_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "macro_recall": round(float(recall_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "per_class_f1": {str(i): round(float(v), 4) for i, v in enumerate(per_class_f1)},
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=list(range(n_classes))).tolist(),
    }
