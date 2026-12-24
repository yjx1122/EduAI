"""生成可复现的教育模拟数据（SYNTHETIC_EDUCATIONAL_DATA）。

流程：
1. 读取现有 EduAI 业务数据库中的学生 ID 与已发布课程 ID（只读，不回写）。
2. 把真实演示学生 / 课程纳入模拟训练数据，其余学生与课程使用独立 ID 命名空间。
3. 模拟学生潜在属性、课程属性、选课行为、带时间顺序的学习行为、阶段作业与最终成绩。

最终成绩由潜在能力、课程难度、真实学习投入、阶段表现与随机扰动共同决定，
不是输入特征的固定加权公式；分类标签也从不作为特征输入。
"""

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Dict, List

import numpy as np

from ml.config import (
    COURSE_PERIOD_DAYS,
    DATA_SOURCE_TAG,
    MAX_COURSES_PER_STUDENT,
    MIN_COURSES_PER_STUDENT,
    N_CATEGORIES,
    N_SYNTHETIC_COURSES,
    N_SYNTHETIC_STUDENTS,
    PREDICT_CUTOFF_RATIO,
    RAW_DIR,
    SEED,
    SYNTHETIC_COURSE_ID_BASE,
    SYNTHETIC_USER_ID_BASE,
)

CATEGORY_NAMES = ["编程开发", "计算机基础", "人工智能", "数据科学", "软件工程", "Web技术"]
DIFFICULTIES = ["beginner", "intermediate", "advanced"]


def read_business_ids(db_path: Path) -> Dict[str, List[int]]:
    """只读查询业务库中的演示 ID；数据库不存在时返回空列表。"""
    if not db_path.exists():
        return {"student_ids": [], "course_ids": [], "category_names": []}
    connection = sqlite3.connect("file:%s?mode=ro" % db_path.as_posix(), uri=True)
    try:
        student_ids = [row[0] for row in connection.execute(
            "SELECT id FROM users WHERE role='student' ORDER BY id")]
        course_ids = [row[0] for row in connection.execute(
            "SELECT id FROM courses WHERE status='published' ORDER BY id")]
        category_names = [row[0] for row in connection.execute(
            "SELECT name FROM categories ORDER BY sort_order, id")]
    finally:
        connection.close()
    return {"student_ids": student_ids, "course_ids": course_ids, "category_names": category_names}


def _softmax(values: np.ndarray) -> np.ndarray:
    shifted = values - values.max()
    exp = np.exp(shifted)
    return exp / exp.sum()


def generate(rng: np.random.Generator, business: Dict[str, List[int]]) -> Dict[str, object]:
    real_students = business["student_ids"]
    real_courses = business["course_ids"]
    n_students = max(N_SYNTHETIC_STUDENTS, len(real_students) + 50)
    n_courses = max(N_SYNTHETIC_COURSES, len(real_courses) + 10)

    # ---------------------------------------------------------------- 课程属性
    course_ids = real_courses + [SYNTHETIC_COURSE_ID_BASE + i for i in range(n_courses - len(real_courses))]
    courses = []
    for index, course_id in enumerate(course_ids):
        category = index % N_CATEGORIES if index < len(real_courses) else int(rng.integers(0, N_CATEGORIES))
        courses.append({
            "course_id": int(course_id),
            "category": int(category),
            "difficulty": float(rng.uniform(0.2, 0.9)),
            "popularity": float(rng.beta(2.0, 3.0)),
            "workload": float(rng.uniform(6, 14)),
            "chapter_count": int(rng.integers(5, 13)),
            "is_business_course": index < len(real_courses),
        })

    # ---------------------------------------------------------------- 学生属性
    student_ids = real_students + [SYNTHETIC_USER_ID_BASE + i for i in range(n_students - len(real_students))]
    students = []
    for index, student_id in enumerate(student_ids):
        interest = _softmax(rng.normal(0, 1, N_CATEGORIES) + rng.uniform(-0.3, 0.3, N_CATEGORIES))
        students.append({
            "student_id": int(student_id),
            "interest": interest.tolist(),
            "ability": float(np.clip(rng.normal(0.62, 0.14), 0.2, 0.98)),
            "initiative": float(np.clip(rng.normal(0.6, 0.18), 0.05, 1.0)),
            "regularity": float(np.clip(rng.normal(0.6, 0.18), 0.05, 1.0)),
            "homework_tendency": float(np.clip(rng.normal(0.7, 0.15), 0.1, 1.0)),
            "is_business_student": index < len(real_students),
        })

    course_pop = np.array([c["popularity"] for c in courses])
    course_cat = np.array([c["category"] for c in courses])

    interactions = []
    for student in students:
        interest = np.array(student["interest"])
        ability = student["ability"]
        target = int(rng.integers(MIN_COURSES_PER_STUDENT, MAX_COURSES_PER_STUDENT + 1))
        affinity = interest[course_cat] * 2.2 + course_pop * 1.2 - np.abs(
            np.array([c["difficulty"] for c in courses]) - ability) * 1.5
        noise = rng.normal(0, 0.8, n_courses)
        ranked = np.argsort(-(affinity + noise))[:target]
        for rank, course_index in enumerate(sorted(ranked, key=lambda i: rng.random())):
            course = courses[course_index]
            enroll_day = float(rng.uniform(0, 40))
            interactions.append({
                "student_id": student["student_id"],
                "course_id": course["course_id"],
                "course_index": int(course_index),
                "student": student,
                "course": course,
                "enroll_day": enroll_day,
                "_order": rank,
            })

    # ---------------------------------------------------------------- 逐课程模拟学习过程
    logs, assignments, submissions, outcomes = [], [], [], []
    for item in interactions:
        student, course = item["student"], item["course"]
        chapter_count = course["chapter_count"]
        period = COURSE_PERIOD_DAYS
        cutoff_day = item["enroll_day"] + period * PREDICT_CUTOFF_RATIO
        end_day = item["enroll_day"] + period

        effort = np.clip(
            student["initiative"] * rng.normal(1.0, 0.2)
            + 0.15 * (1 - course["difficulty"]) + rng.normal(0, 0.1), 0.05, 1.3)
        active_days = int(np.clip(period * (0.05 + 0.15 * effort) * rng.uniform(0.85, 1.15), 3, 20))
        day_pool = np.sort(rng.choice(np.arange(period), size=active_days, replace=False))

        total_minutes = 0.0
        chapter_progress = np.zeros(chapter_count)
        for day in day_pool:
            n_sessions = 1 + int(rng.poisson(0.3 * student["regularity"]))
            for _ in range(n_sessions):
                session_day = min(period - 1, day)
                minutes = float(rng.gamma(2.0, 12.0 * effort) + 5) * (1 + course["workload"] / 40)
                minutes = min(minutes, 120.0)
                chapter = int(rng.integers(0, chapter_count))
                timestamp = item["enroll_day"] + session_day + rng.uniform(0.1, 0.9)
                delta = float(rng.uniform(0.05, 0.2))
                logs.append({
                    "student_id": student["student_id"], "course_id": course["course_id"],
                    "chapter_index": chapter, "day": float(timestamp), "minutes": round(minutes, 2),
                    "progress_delta": round(delta, 4),
                })
                total_minutes += minutes
                chapter_progress[chapter] += delta
        completed_ratio = float(np.clip(chapter_progress.mean(), 0, 0.98))

        # 阶段作业：每 10 天发布一个，截止日在发布后 4 天
        n_assignments = 5
        assignment_scores = []
        for k in range(n_assignments):
            release = item["enroll_day"] + 5 + k * 10
            deadline = release + 4
            total_score = 100
            submitted = bool(rng.random() < np.clip(student["homework_tendency"] * effort + 0.1, 0, 0.98))
            score = None
            if submitted:
                quality = np.clip(
                    0.45 * student["ability"] + 0.35 * effort + 0.2 * (1 - course["difficulty"])
                    + rng.normal(0, 0.1), 0.05, 1.0)
                score = round(float(quality) * total_score, 1)
                assignment_scores.append(score / total_score)
            assignments.append({
                "assignment_key": "%d-%d-%d" % (student["student_id"], course["course_id"], k),
                "student_id": student["student_id"], "course_id": course["course_id"],
                "release_day": float(release), "deadline_day": float(deadline),
                "total_score": total_score,
            })
            submissions.append({
                "assignment_key": "%d-%d-%d" % (student["student_id"], course["course_id"], k),
                "student_id": student["student_id"], "course_id": course["course_id"],
                "submitted": submitted, "submitted_day": float(deadline - rng.uniform(0, 3)) if submitted else None,
                "graded_day": float(deadline + rng.uniform(0, 2)) if submitted else None,
                "score": score,
            })

        stage_mean = float(np.mean(assignment_scores)) if assignment_scores else 0.5
        latent = (
            0.42 * student["ability"]
            + 0.22 * np.clip(effort, 0, 1)
            + 0.16 * completed_ratio
            + 0.14 * stage_mean
            + 0.06 * (1 - course["difficulty"])
            + rng.normal(0, 0.07)
        )
        final_score = float(np.clip(50 + 48 * latent + rng.normal(0, 4), 20, 100))
        usual_score = float(np.clip(55 + 40 * stage_mean + 10 * completed_ratio + rng.normal(0, 5), 20, 100))
        total_score = round(0.4 * usual_score + 0.6 * final_score, 2)
        outcomes.append({
            "student_id": student["student_id"], "course_id": course["course_id"],
            "enroll_day": item["enroll_day"], "end_day": float(end_day), "cutoff_day": float(cutoff_day),
            "total_minutes": round(total_minutes, 2), "completed_ratio": completed_ratio,
            "final_score": round(final_score, 2), "usual_score": round(usual_score, 2),
            "total_score": total_score,
            "level": int(3 if total_score >= 90 else 2 if total_score >= 80 else 1 if total_score >= 70 else 0),
        })

    return {
        "tag": DATA_SOURCE_TAG,
        "students": students,
        "courses": courses,
        "interactions": [{k: v for k, v in i.items() if k not in ("student", "course")} for i in interactions],
        "logs": logs,
        "assignments": assignments,
        "submissions": submissions,
        "outcomes": outcomes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="生成可复现教育模拟数据")
    parser.add_argument("--db", default=None, help="业务数据库路径（只读）")
    parser.add_argument("--out", default=str(RAW_DIR / "synthetic_edu.json"))
    args = parser.parse_args()
    from ml.config import BUSINESS_DB

    business = read_business_ids(Path(args.db) if args.db else BUSINESS_DB)
    rng = np.random.default_rng(SEED)
    dataset = generate(rng, business)
    dataset["seed"] = SEED
    dataset["config"] = {
        "n_synthetic_students": N_SYNTHETIC_STUDENTS,
        "n_synthetic_courses": N_SYNTHETIC_COURSES,
        "business_students": len(business["student_ids"]),
        "business_courses": len(business["course_ids"]),
        "predict_cutoff_ratio": PREDICT_CUTOFF_RATIO,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(dataset, ensure_ascii=False), encoding="utf-8")
    print("students=%d courses=%d interactions=%d logs=%d prediction_samples=%d -> %s" % (
        len(dataset["students"]), len(dataset["courses"]), len(dataset["interactions"]),
        len(dataset["logs"]), len(dataset["outcomes"]), out_path))


if __name__ == "__main__":
    main()
