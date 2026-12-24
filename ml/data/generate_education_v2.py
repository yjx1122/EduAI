"""V2 模拟教育数据生成器（SYNTHETIC_EDUCATIONAL_DATA_V2）。

与 V1 的关键差异：
- 学生拥有多个潜在属性（知识基础、学习效率、积极性、稳定性、可用时间、课程偏好、考试波动），
  属性之间有适度相关，但不直接作为模型输入。
- 学习过程按天模拟：每日是否学习、学习多少分钟、推进到哪个章节，
  章节只有在累计有效学习时间达到该章需求后才完成（完成率来自真实过程，而不是随机指定）。
- 作业具有真实时间关系（发布 ≤ 提交 ≤ 批改），得分由当时掌握程度、能力、投入、难度与扰动共同决定。
- 最终成绩由整个课程的学习结果（含截点之后的学习与期末考试）决定，
  与业务系统一致：total = 0.4 × 平时成绩 + 0.6 × 期末成绩。

数据明确标记为合成数据，不写入业务数据库。
"""

import argparse
import json
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

DATA_TAG_V2 = "SYNTHETIC_EDUCATIONAL_DATA_V2"
CATEGORY_NAMES = ["编程开发", "计算机基础", "人工智能", "数据科学", "软件工程", "Web技术"]
N_CATEGORIES = len(CATEGORY_NAMES)
SNAPSHOT_RATIOS = (0.2, 0.4, 0.6, 0.8)
SYNTHETIC_USER_ID_BASE = 900000
SYNTHETIC_COURSE_ID_BASE = 800000
DEFAULT_SEED = 3407
OUT_DIR = Path(__file__).resolve().parent / "generated_v2"


def _clip(value: float, low: float, high: float) -> float:
    return float(min(high, max(low, value)))


def _attributes(rng: np.random.Generator) -> Dict:
    """学生潜在属性：共享一个潜在因子 + 噪声，属性之间适度相关。"""
    shared = rng.normal(0, 1)
    ability = _clip(0.62 + 0.12 * shared + rng.normal(0, 0.10), 0.2, 0.97)
    efficiency = _clip(0.60 + 0.10 * shared + rng.normal(0, 0.13), 0.15, 0.98)
    motivation = _clip(0.58 + 0.14 * shared + rng.normal(0, 0.16), 0.03, 1.0)
    consistency = _clip(0.55 + 0.10 * shared + rng.normal(0, 0.18), 0.02, 1.0)
    available_time = _clip(rng.lognormal(mean=np.log(110), sigma=0.45), 25, 420)
    preference = rng.dirichlet(np.full(N_CATEGORIES, 1.6))
    exam_variability = _clip(rng.gamma(2.0, 0.06), 0.02, 0.6)
    return {
        "prior_ability": ability, "learning_efficiency": efficiency, "motivation": motivation,
        "consistency": consistency, "available_time_min": available_time,
        "subject_preference": preference.tolist(), "exam_variability": exam_variability,
    }


def _course(rng: np.random.Generator, course_id: int) -> Dict:
    duration_weeks = int(rng.integers(8, 17))
    difficulty = _clip(rng.normal(0.52, 0.16), 0.15, 0.92)
    chapter_count = int(rng.integers(6, 17))
    base_minutes = float(rng.uniform(35, 95))
    chapter_minutes = base_minutes * (0.7 + 0.8 * difficulty) * rng.normal(1.0, 0.15, chapter_count)
    return {
        "course_id": course_id,
        "title": "模拟课程-%d" % course_id,
        "category": int(rng.integers(0, N_CATEGORIES)),
        "difficulty": difficulty,
        "chapter_count": chapter_count,
        "chapter_est_minutes": [round(float(x), 2) for x in np.clip(chapter_minutes, 12, 240)],
        "duration_days": duration_weeks * 7,
        "duration_weeks": duration_weeks,
        "n_assignments": int(rng.integers(2, 7)),
        "assignment_difficulty": _clip(rng.normal(0.5, 0.15), 0.15, 0.9),
        "knowledge_requirement": _clip(0.35 + 0.5 * difficulty + rng.normal(0, 0.08), 0.2, 0.95),
    }


def _simulate_course(rng: np.random.Generator, student: Dict, course: Dict,
                     enroll_day: float) -> Dict:
    """按天模拟一名学生在一个课程中的学习、作业与最终成绩。"""
    period = course["duration_days"]
    chapters = course["chapter_count"]
    required = np.asarray(course["chapter_est_minutes"], dtype=np.float64)
    required = required / max(0.2, student["learning_efficiency"])
    required = required * (0.7 + 0.6 * course["difficulty"])
    preference = student["subject_preference"][course["category"]]
    ability = student["prior_ability"]
    motivation = student["motivation"]
    consistency = student["consistency"]
    available = student["available_time_min"]

    # 最多模拟到最后一个快照（80%），之后的学习只用于最终成绩的潜在结果。
    simulate_days = int(period * max(SNAPSHOT_RATIOS)) + 1
    progress = np.zeros(chapters)
    chapter_index = 0
    logs: List[Dict] = []
    study_days = 0
    for day in range(simulate_days):
        weekday = int((enroll_day + day)) % 7
        weekend_bonus = 0.22 if weekday >= 5 else 0.0
        p_study = _clip(0.10 + 0.55 * motivation + 0.20 * consistency + weekend_bonus
                        + 0.15 * preference - 0.18 * course["difficulty"]
                        + rng.normal(0, 0.12), 0.02, 0.95)
        if rng.random() > p_study:
            continue
        if rng.random() > 0.35 + 0.5 * consistency:  # 不稳定的学生容易“来了就走”
            continue
        study_days += 1
        minutes = _clip(available * rng.gamma(1.6, 0.45) * (0.6 + 0.6 * motivation), 2, available)
        remaining = minutes
        while remaining > 0 and chapter_index < chapters:
            need_minutes = max(1e-6, required[chapter_index] * (1.0 - progress[chapter_index]))
            used = min(remaining, need_minutes)
            delta = used / required[chapter_index]
            logs.append({
                "student_id": student["student_id"], "course_id": course["course_id"],
                "chapter_index": chapter_index, "day": round(enroll_day + day + rng.uniform(0.1, 0.9), 4),
                "minutes": round(float(used), 2), "progress_delta": round(float(delta), 6),
            })
            progress[chapter_index] += delta
            remaining -= used
            if progress[chapter_index] >= 1.0 - 1e-9:
                progress[chapter_index] = 1.0
                chapter_index += 1
        if chapter_index >= chapters:
            # 提前完成：之后偶尔复习，不再推进章节。
            if rng.random() < 0.3:
                logs.append({
                    "student_id": student["student_id"], "course_id": course["course_id"],
                    "chapter_index": chapters - 1, "day": round(enroll_day + day + rng.uniform(0.1, 0.9), 4),
                    "minutes": round(float(minutes * 0.4), 2), "progress_delta": 0.0,
                })

    # 截点前已完成章节数（按章节首次完成的那条日志计）。
    first_complete_day: Dict[int, float] = {}
    running = np.zeros(chapters)
    for log in logs:
        running[log["chapter_index"]] += log["progress_delta"]
        if running[log["chapter_index"]] >= 1.0 - 1e-9 and log["chapter_index"] not in first_complete_day:
            first_complete_day[log["chapter_index"]] = log["day"]
    completed_at = {ratio: sum(1 for d in first_complete_day.values() if d < enroll_day + period * ratio)
                    for ratio in SNAPSHOT_RATIOS}

    # ---------------------------------------------------------------- 作业
    n_assignments = course["n_assignments"]
    assignments, submissions = [], []
    score_ratios = []
    for k in range(n_assignments):
        release = enroll_day + period * (k + 1) / (n_assignments + 1)
        deadline = release + period * 0.08
        total_score = 100
        key = "%d-%d-%d" % (student["student_id"], course["course_id"], k)
        assignments.append({"assignment_key": key, "student_id": student["student_id"],
                            "course_id": course["course_id"], "release_day": round(release, 4),
                            "deadline_day": round(deadline, 4), "total_score": total_score})
        mastery = float(np.clip(
            sum(min(1.0, p) for p in progress) / max(1, chapters), 0, 1))
        p_submit = _clip(0.25 + 0.6 * motivation + 0.25 * consistency - 0.15 * course["difficulty"]
                         + rng.normal(0, 0.1), 0.02, 0.97)
        submitted = bool(rng.random() < p_submit)
        late = bool(submitted and rng.random() < 0.15)
        submitted_day = None
        graded_day = None
        score = None
        if submitted:
            submitted_day = release + period * (0.09 if late else rng.uniform(0.02, 0.07))
            graded_day = submitted_day + rng.uniform(1, 4)
            quality = _clip(0.35 * ability + 0.25 * mastery + 0.20 * motivation
                            + 0.10 * (1 - course["assignment_difficulty"])
                            + rng.normal(0, 0.10) - (0.05 if late else 0), 0.02, 1.0)
            score = round(float(quality) * total_score, 1)
            score_ratios.append(score / total_score)
        submissions.append({"assignment_key": key, "student_id": student["student_id"],
                            "course_id": course["course_id"], "submitted": submitted,
                            "late": late, "submitted_day": None if submitted_day is None else round(submitted_day, 4),
                            "graded_day": None if graded_day is None else round(graded_day, 4),
                            "score": score, "total_score": total_score})

    # ---------------------------------------------------------------- 最终成绩（含截点后学习与考试）
    final_mastery = _clip(0.55 * (chapter_index / chapters) + 0.25 * ability
                          + 0.10 * motivation + rng.normal(0, 0.06), 0, 1)
    usual = float(np.mean(score_ratios)) if score_ratios else _clip(
        0.45 + 0.25 * ability + rng.normal(0, 0.08), 0.2, 1.0)
    usual = _clip(100 * (0.45 + 0.50 * usual + 0.10 * final_mastery), 0, 100)
    exam = _clip(100 * (0.40 + 0.50 * ability + 0.25 * final_mastery - 0.15 * course["difficulty"]
                        + rng.normal(0, student["exam_variability"] * 0.25)), 0, 100)
    total = round(0.4 * usual + 0.6 * exam, 2)
    level = int(3 if total >= 90 else 2 if total >= 80 else 1 if total >= 70 else 0)

    outcomes = []
    for ratio in SNAPSHOT_RATIOS:
        outcomes.append({
            "student_id": student["student_id"], "course_id": course["course_id"],
            "enroll_day": round(enroll_day, 4), "cutoff_ratio": ratio,
            "cutoff_day": round(enroll_day + period * ratio, 4),
            "end_day": round(enroll_day + period, 4),
            "completed_chapters_at_cutoff": completed_at[ratio],
            "final_score": round(exam, 2), "usual_score": round(usual, 2), "total_score": total,
            "level": level,
        })
    return {"logs": logs, "assignments": assignments, "submissions": submissions,
            "outcomes": outcomes, "study_days": study_days, "chapters_studied": chapter_index}


def generate_v2(seed: int = DEFAULT_SEED, n_students: int = 3000, n_courses: int = 60,
                min_courses: int = 6, max_courses: int = 12,
                user_id_base: int = SYNTHETIC_USER_ID_BASE) -> Dict:
    rng = np.random.default_rng(seed)
    courses = [_course(rng, SYNTHETIC_COURSE_ID_BASE + i) for i in range(n_courses)]
    students = []
    for i in range(n_students):
        attributes = _attributes(rng)
        attributes["student_id"] = user_id_base + i
        students.append(attributes)

    course_difficulty = np.array([c["difficulty"] for c in courses])
    course_category = np.array([c["category"] for c in courses])
    interactions, logs, assignments, submissions, outcomes = [], [], [], [], []
    for student in students:
        preference = np.array(student["subject_preference"])
        target = int(rng.integers(min_courses, max_courses + 1))
        affinity = (2.0 * preference[course_category] - 1.2 * np.abs(course_difficulty - student["prior_ability"])
                    + rng.normal(0, 0.6, n_courses))
        chosen = np.argsort(-affinity)[:target]
        order = rng.permutation(chosen)
        for rank, course_index in enumerate(order):
            course = courses[int(course_index)]
            enroll_day = float(rng.uniform(0, 120))
            interactions.append({"student_id": student["student_id"], "course_id": course["course_id"],
                                 "enroll_day": enroll_day, "rank": int(rank)})
            simulated = _simulate_course(rng, student, course, enroll_day)
            logs.extend(simulated["logs"])
            assignments.extend(simulated["assignments"])
            submissions.extend(simulated["submissions"])
            outcomes.extend(simulated["outcomes"])

    logs.sort(key=lambda row: (row["student_id"], row["course_id"], row["day"]))
    return {
        "tag": DATA_TAG_V2,
        "seed": seed,
        "config": {"n_students": n_students, "n_courses": n_courses,
                   "courses_per_student": [min_courses, max_courses],
                   "snapshot_ratios": list(SNAPSHOT_RATIOS), "user_id_base": user_id_base},
        "students": [{k: v for k, v in s.items() if k != "subject_preference"} | {
            "interest": s["subject_preference"]} for s in students],
        "courses": courses,
        "interactions": interactions,
        "logs": logs,
        "assignments": assignments,
        "submissions": submissions,
        "outcomes": outcomes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="生成 V2 合成教育数据")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--students", type=int, default=3000)
    parser.add_argument("--courses", type=int, default=60)
    parser.add_argument("--out", default=str(OUT_DIR / "synthetic_edu_v2.json"))
    args = parser.parse_args()
    dataset = generate_v2(args.seed, args.students, args.courses)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(dataset, ensure_ascii=False), encoding="utf-8")
    levels = np.bincount([o["level"] for o in dataset["outcomes"]], minlength=4)
    print("students=%d courses=%d interactions=%d logs=%d assignments=%d submissions=%d outcomes=%d levels=%s -> %s" % (
        len(dataset["students"]), len(dataset["courses"]), len(dataset["interactions"]),
        len(dataset["logs"]), len(dataset["assignments"]), len(dataset["submissions"]),
        len(dataset["outcomes"]), levels.tolist(), out_path))


if __name__ == "__main__":
    main()
