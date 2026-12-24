"""对照基线：Popularity 热门推荐；Majority Class 与 Logistic Regression。

所有基线使用与神经网络完全相同的数据划分、评估用户、候选集合与指标实现，
不修改测试集、不削弱基线。
"""

from collections import Counter
from typing import Dict, List

import numpy as np

from ml.training.evaluate import classification_metrics, ranking_metrics


def popularity_metrics(arrays: Dict) -> Dict:
    """Popularity 只使用训练集正样本统计课程热度。

    与 NeuMF 使用相同的评估用户、完整候选集合与已知交互过滤规则。
    """
    train_rows = arrays["tensors"]["train"]["raw"]
    val_rows = arrays["tensors"]["val"]["raw"]
    test_rows = arrays["tensors"]["test"]["raw"]
    counter = Counter(row["course_id"] for row in train_rows if row["label"] == 1)
    order = [course for course, _ in counter.most_common()]
    mapping = arrays["mapping"]["course_id_to_index"]
    course_ids = sorted((int(c) for c in mapping), key=lambda c: mapping[str(c)])
    seen = set(order)
    order = order + [c for c in course_ids if c not in seen]
    unknown = [row["course_id"] for row in test_rows if str(row["course_id"]) not in mapping]
    assert not unknown, "测试课程必须存在于映射中"

    excluded: Dict[int, set] = {}
    for rows in (train_rows, val_rows):
        for row in rows:
            if row["label"] == 1:
                excluded.setdefault(row["user_id"], set()).add(row["course_id"])
    targets: Dict[int, List[int]] = {}
    for row in test_rows:
        if row["label"] == 1:
            targets.setdefault(row["user_id"], []).append(row["course_id"])

    rankings, candidate_counts = {}, []
    for user in targets:
        blocked = excluded.get(user, set())
        ranking = [c for c in order if c not in blocked]
        rankings[user] = ranking
        candidate_counts.append(len(ranking))
    metrics = ranking_metrics(rankings, targets, (5, 10))
    metrics["avg_candidates"] = round(float(np.mean(candidate_counts)), 2)
    return metrics


def majority_baseline(y_train: np.ndarray, y_test: np.ndarray) -> Dict:
    majority = int(np.bincount(y_train).argmax())
    prediction = np.full_like(y_test, majority)
    result = classification_metrics(y_test, prediction)
    result["majority_class"] = majority
    return result


def logistic_regression_baseline(X_train: np.ndarray, y_train: np.ndarray,
                                 X_test: np.ndarray, y_test: np.ndarray) -> Dict:
    from sklearn.linear_model import LogisticRegression

    model = LogisticRegression(max_iter=2000, random_state=3407)
    model.fit(X_train, y_train)
    prediction = model.predict(X_test)
    result = classification_metrics(y_test, prediction)
    result["model"] = "LogisticRegression"
    return result
