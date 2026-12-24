"""特征工程：ID 映射、NCF 历史行为特征、M5 六维特征（严格时间截点）。

关键约束：
- 所有特征只使用时间截点之前的事件，绝不读取截点之后的数据。
- 最终成绩 / 等级只作为标签，从不进入输入特征。
- 标准化、缺失值填补参数只在训练集拟合。
"""

from collections import defaultdict
from typing import Dict, List, Optional, Sequence

import numpy as np

from ml.config import HISTORY_WINDOW, N_CATEGORIES

FEATURE_NAMES = [
    "total_effective_minutes",
    "recent_7d_minutes",
    "completed_chapter_ratio",
    "active_days_14d",
    "assignment_submission_rate",
    "graded_assignment_mean_score",
]

HISTORY_FEATURE_NAMES = (
    ["cat_log_share_%d" % i for i in range(N_CATEGORIES)]
    + ["cat_minutes_share_%d" % i for i in range(N_CATEGORIES)]
    + ["history_completion_ratio", "history_activity_level"]
)


def build_id_mapping(student_ids: Sequence[int], course_ids: Sequence[int]) -> Dict[str, Dict]:
    """建立业务 ID -> embedding 索引映射（不假设 ID 连续）。"""
    return {
        "user_id_to_index": {str(int(s)): i for i, s in enumerate(sorted(set(int(x) for x in student_ids)))},
        "course_id_to_index": {str(int(c)): i for i, c in enumerate(sorted(set(int(x) for x in course_ids)))},
    }


def history_features(
    logs: Sequence[Dict],
    course_category: Dict[int, int],
    cutoff: float,
    window: int = HISTORY_WINDOW,
) -> List[float]:
    """从截点前最近 window 条学习行为提取轻量辅助特征（不使用序列模型）。"""
    past = [log for log in logs if log["day"] < cutoff][-window:]
    cat_logs = np.zeros(N_CATEGORIES)
    cat_minutes = np.zeros(N_CATEGORIES)
    chapters_done = 0
    for log in past:
        category = course_category.get(log["course_id"], 0)
        if not 0 <= category < N_CATEGORIES:
            # 未知类别不并入任何一个类别桶，避免越界或错误复用。
            continue
        cat_logs[category] += 1
        cat_minutes[category] += log["minutes"]
        chapters_done += int(log.get("progress_delta", 0) >= 0.15)
    log_total = cat_logs.sum()
    min_total = cat_minutes.sum()
    if log_total > 0:
        cat_logs = cat_logs / log_total
    if min_total > 0:
        cat_minutes = cat_minutes / min_total
    span_days = 0.0
    if past:
        span_days = max(1.0, past[-1]["day"] - past[0]["day"])
    activity = float(np.clip(len(past) / max(span_days, 1.0) / 5.0, 0, 1))
    completion = float(np.clip(chapters_done / max(len(past), 1), 0, 1))
    return [round(float(x), 6) for x in list(cat_logs) + list(cat_minutes) + [completion, activity]]


def six_dim_features(
    course_logs: Sequence[Dict],
    chapter_count: int,
    assignments: Sequence[Dict],
    submissions: Sequence[Dict],
    cutoff: float,
    completed_chapters: Optional[int] = None,
) -> Dict[str, Optional[float]]:
    """计算 M5 六维特征；不可用的特征返回 None，由训练集拟合的填补参数处理。

    离线训练与在线推理共用本函数：
    - 离线：章节完成率按“截点前每章累计进度 >= 100%”统计。
    - 在线：直接传入数据库中已完成的章节数 completed_chapters。
    时间均以“相对截点的天数”（cutoff=0 表示现在）表示。
    """
    logs = [log for log in course_logs if log["day"] < cutoff]
    minutes = [log["minutes"] for log in logs]
    total_minutes = float(sum(minutes))
    recent_7 = float(sum(log["minutes"] for log in logs if log["day"] >= cutoff - 7))
    active_days = len({int(log["day"]) for log in logs if log["day"] >= cutoff - 14})
    if completed_chapters is None:
        chapter_total = defaultdict(float)
        for log in logs:
            chapter_total[log["chapter_index"]] += log.get("progress_delta", 0.0)
        completed = sum(1 for value in chapter_total.values() if value >= 1.0)
    else:
        completed = int(completed_chapters)
    completed_ratio = float(np.clip(completed / chapter_count, 0, 1)) if chapter_count else 0.0

    published = [a for a in assignments if a["release_day"] < cutoff]
    submitted = {s["assignment_key"] for s in submissions
                 if s["submitted"] and s["submitted_day"] is not None and s["submitted_day"] < cutoff}
    applicable = {a["assignment_key"] for a in published}
    submission_rate = (len(submitted & applicable) / len(applicable)) if applicable else None

    # 离线训练样本的 score 为百分制原始分；在线推理直接用 score_ratio（得分 / 满分）。
    # 先算每次作业的得分率，再取平均。
    graded_scores = [
        s["score_ratio"] if s.get("score_ratio") is not None else s["score"] / 100.0
        for s in submissions
        if (s.get("score_ratio") is not None or s["score"] is not None)
        and s["graded_day"] is not None and s["graded_day"] < cutoff
    ]
    mean_score = float(np.mean(graded_scores)) if graded_scores else None

    return {
        "total_effective_minutes": round(total_minutes, 2),
        "recent_7d_minutes": round(recent_7, 2),
        "completed_chapter_ratio": round(completed_ratio, 4),
        "active_days_14d": float(active_days),
        "assignment_submission_rate": None if submission_rate is None else round(submission_rate, 4),
        "graded_assignment_mean_score": None if mean_score is None else round(mean_score, 4),
    }


def fit_preprocessor(matrix: np.ndarray) -> Dict:
    """仅在训练集拟合：缺失值用列中位数填补，再做 z-score 标准化。"""
    matrix = np.asarray(matrix, dtype=np.float64)
    medians, means, stds = [], [], []
    for column in range(matrix.shape[1]):
        values = matrix[:, column]
        known = values[~np.isnan(values)]
        median = float(np.median(known)) if known.size else 0.0
        filled = np.where(np.isnan(values), median, values)
        mean = float(filled.mean())
        std = float(filled.std())
        medians.append(median)
        means.append(mean)
        stds.append(std if std > 1e-8 else 1.0)
    return {"impute_median": medians, "mean": means, "std": stds,
            "feature_names": list(FEATURE_NAMES), "method": "median_impute_then_zscore"}


def transform(matrix: np.ndarray, preprocessor: Dict) -> np.ndarray:
    """使用已拟合参数转换（验证集 / 测试集 / 在线推理共用同一函数）。"""
    matrix = np.asarray(matrix, dtype=np.float64)
    result = np.empty_like(matrix)
    for column in range(matrix.shape[1]):
        values = matrix[:, column]
        values = np.where(np.isnan(values), preprocessor["impute_median"][column], values)
        result[:, column] = (values - preprocessor["mean"][column]) / preprocessor["std"][column]
    return result


def group_split_by_student(student_ids: Sequence[int], seed: int = 3407,
                           ratios: Sequence[float] = (0.7, 0.15, 0.15)) -> Dict[str, List[int]]:
    """按学生分组划分，避免同一学生的样本同时出现在训练集和测试集。"""
    unique = sorted(set(int(s) for s in student_ids))
    rng = np.random.default_rng(seed)
    shuffled = list(rng.permutation(unique))
    n = len(shuffled)
    n_train = int(n * ratios[0])
    n_val = int(n * ratios[1])
    train = set(shuffled[:n_train])
    val = set(shuffled[n_train:n_train + n_val])
    split = {"train": [], "val": [], "test": []}
    for index, student_id in enumerate(student_ids):
        key = "train" if student_id in train else "val" if student_id in val else "test"
        split[key].append(index)
    return split
