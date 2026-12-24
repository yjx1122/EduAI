# -*- coding: utf-8 -*-
"""EduAI 演示数据初始化脚本。

用法（在项目根目录）：
    .\\.venv\\Scripts\\python.exe scripts\\seed_data.py
    .\\.venv\\Scripts\\python.exe scripts\\seed_data.py --force

设计要点：
- 固定随机种子 3407，保证可重复。
- 默认幂等：已存在演示账号时直接跳过，不会重复插入。
- --force 会清空本地演示数据库后重新生成（仅用于本地演示环境）。
"""

import argparse
import json
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(BASE_DIR / "backend"))

from app.core.config import settings  # noqa: E402
from app.core.database import Base, SessionLocal, engine, init_db  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models import (  # noqa: E402
    Assignment,
    Category,
    Chapter,
    Course,
    Enrollment,
    Grade,
    LearningLog,
    LearningProgress,
    Submission,
    User,
)
from seed_content import (  # noqa: E402
    ADMIN,
    CATEGORIES,
    COURSES,
    DEMO_STUDENT,
    OTHER_STUDENT_NAMES,
    STUDENT_AVATARS,
    TEACHERS,
    lesson_md,
)

SEED = 3407
DEMO_PASSWORD = "EduAI@123"
MARKER_FILE = BASE_DIR / "data" / ".demo_seeded"

# 演示学生已选课程：slug -> 已完成章节数（"completed" 表示整门课程已完成）
DEMO_STUDENT_COURSES = [
    ("python", 5, "active"),
    ("algorithms", 3, "active"),
    ("deep-learning", 2, "active"),
    ("vue", 4, "active"),
    ("data-viz", 1, "active"),
    ("os", 7, "completed"),
]

STUDY_ACTIONS = [("study", 0.62), ("view_course", 0.14), ("start_learning", 0.10), ("complete_chapter", 0.14)]
ACTION_DURATION = {
    "study": (300, 1800),
    "view_course": (40, 150),
    "start_learning": (60, 240),
    "complete_chapter": (180, 600),
}


def grade_level(total):
    if total >= 90:
        return "excellent"
    if total >= 80:
        return "good"
    if total >= 70:
        return "medium"
    return "poor"


def weighted_choice(rng, pairs):
    value = rng.random()
    acc = 0.0
    for item, weight in pairs:
        acc += weight
        if value <= acc:
            return item
    return pairs[-1][0]


def clear_all_data(db):
    """按外键依赖顺序清空数据，仅用于 --force。"""
    for model in (
        LearningLog,
        LearningProgress,
        Submission,
        Grade,
        Assignment,
        Enrollment,
        Chapter,
        Course,
        Category,
        User,
    ):
        db.query(model).delete()
    db.commit()


def seed_demo_data(force=False):
    init_db()
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.username.in_(["student", "teacher", "admin"])).first()
        if existing is not None and not force:
            message = "演示数据已存在，跳过初始化（如需重新生成请加 --force）。"
            print(message)
            return {"skipped": True, "message": message}

        if force:
            print("警告：--force 将清空当前数据库中的全部业务数据并重新生成演示数据。")
            clear_all_data(db)

        rng = random.Random(SEED)
        now = datetime.now()

        # 演示账号密码相同，只计算一次哈希（argon2 有意设计得较慢）。
        demo_password_hash = hash_password(DEMO_PASSWORD)

        # ---------- 用户 ----------
        admin_username, admin_name, admin_email, admin_avatar = ADMIN
        admin = User(
            username=admin_username,
            password_hash=demo_password_hash,
            real_name=admin_name,
            email=admin_email,
            avatar=admin_avatar,
            role="admin",
            status="active",
            created_at=now - timedelta(days=95),
        )
        db.add(admin)

        teachers = []
        for index, (username, real_name, email, avatar) in enumerate(TEACHERS):
            teacher = User(
                username=username,
                password_hash=demo_password_hash,
                real_name=real_name,
                email=email,
                avatar=avatar,
                role="teacher",
                status="active",
                created_at=now - timedelta(days=90 - index * 5),
            )
            db.add(teacher)
            teachers.append(teacher)

        students = []
        student_username, student_name, student_email, student_avatar = DEMO_STUDENT
        demo_student = User(
            username=student_username,
            password_hash=demo_password_hash,
            real_name=student_name,
            email=student_email,
            avatar=student_avatar,
            role="student",
            status="active",
            created_at=now - timedelta(days=88),
        )
        db.add(demo_student)
        students.append(demo_student)

        for index, name in enumerate(OTHER_STUDENT_NAMES):
            student = User(
                username="student%02d" % (index + 1),
                password_hash=demo_password_hash,
                real_name=name,
                email="student%02d@eduai.local" % (index + 1),
                avatar=STUDENT_AVATARS[index % len(STUDENT_AVATARS)],
                role="student",
                status="disabled" if index == len(OTHER_STUDENT_NAMES) - 1 else "active",
                created_at=now - timedelta(days=rng.randint(5, 85)),
            )
            db.add(student)
            students.append(student)

        db.flush()

        # ---------- 分类 ----------
        categories = {}
        for name, description, icon, sort_order in CATEGORIES:
            category = Category(
                name=name,
                description=description,
                icon=icon,
                sort_order=sort_order,
                created_at=now - timedelta(days=100),
            )
            db.add(category)
            categories[name] = category
        db.flush()

        # ---------- 课程 / 章节 / 作业 ----------
        courses = {}
        course_chapters = {}
        course_assignments = {}
        for spec in COURSES:
            teacher = teachers[spec["teacher"]]
            course = Course(
                category_id=categories[spec["category"]].id,
                teacher_id=teacher.id,
                title=spec["title"],
                subtitle=spec["subtitle"],
                description=spec["description"],
                cover=spec["cover"],
                difficulty=spec["difficulty"],
                estimated_hours=spec["hours"],
                status="published",
                created_at=now - timedelta(days=rng.randint(55, 120)),
                updated_at=now - timedelta(days=rng.randint(1, 20)),
            )
            db.add(course)
            db.flush()
            courses[spec["slug"]] = course

            chapters = []
            for order, (title, minutes, goal, points, practice) in enumerate(spec["chapters"], 1):
                chapter = Chapter(
                    course_id=course.id,
                    title=title,
                    content=lesson_md(spec["title"], title, goal, points, practice),
                    sort_order=order,
                    estimated_minutes=minutes,
                    created_at=course.created_at + timedelta(days=order),
                )
                db.add(chapter)
                chapters.append(chapter)
            db.flush()
            course_chapters[course.id] = chapters

            assignments = []
            for title, description, day_offset, total_score in spec["assignments"]:
                deadline = (now + timedelta(days=day_offset)).replace(
                    hour=23, minute=59, second=0, microsecond=0
                )
                assignment = Assignment(
                    course_id=course.id,
                    title=title,
                    description=description,
                    total_score=total_score,
                    deadline=deadline,
                    status="published",
                    created_at=deadline - timedelta(days=14),
                )
                db.add(assignment)
                assignments.append(assignment)
            db.flush()
            course_assignments[course.id] = assignments

        # ---------- 选课 ----------
        enrollments = []  # (enrollment, course, chapters)
        slug_to_course = courses

        demo_enrollments = {}
        for slug, completed_count, status in DEMO_STUDENT_COURSES:
            course = slug_to_course[slug]
            enrolled_at = now - timedelta(days=80 if status == "completed" else rng.randint(20, 55))
            enrollment = Enrollment(
                student_id=demo_student.id,
                course_id=course.id,
                enrolled_at=enrolled_at,
                status=status,
            )
            db.add(enrollment)
            db.flush()
            demo_enrollments[course.id] = (enrollment, completed_count)
            enrollments.append((enrollment, course, course_chapters[course.id]))

        published_courses = list(courses.values())
        for student in students[1:]:
            picked = rng.sample(published_courses, rng.randint(3, 5))
            completed_course = None
            if rng.random() < 0.25:
                completed_course = picked[0]
            for course in picked:
                enrolled_at = now - timedelta(days=rng.randint(5, 45), hours=rng.randint(0, 20))
                enrollment = Enrollment(
                    student_id=student.id,
                    course_id=course.id,
                    enrolled_at=enrolled_at,
                    status="completed" if course is completed_course else "active",
                )
                db.add(enrollment)
                db.flush()
                enrollments.append((enrollment, course, course_chapters[course.id]))

        # ---------- 学习进度 ----------
        progress_by_student = {}
        for enrollment, course, chapters in enrollments:
            if chapters is None:
                continue
            chapters = sorted(chapters, key=lambda c: c.sort_order)
            total = len(chapters)
            if enrollment.course_id in demo_enrollments:
                completed_count = demo_enrollments[enrollment.course_id][1]
            elif enrollment.status == "completed":
                completed_count = total
            else:
                completed_count = rng.randint(0, max(total - 1, 0))

            is_demo = enrollment.student_id == demo_student.id
            for index, chapter in enumerate(chapters):
                if index < completed_count:
                    completed_at = enrollment.enrolled_at + timedelta(
                        days=rng.uniform(0, max((now - enrollment.enrolled_at).days - 1, 1)),
                        hours=rng.uniform(0, 5),
                    )
                    completed_at = min(completed_at, now - timedelta(hours=rng.randint(1, 48)))
                    if is_demo and enrollment.status != "completed":
                        last_studied = now - timedelta(days=rng.uniform(0, 3))
                    else:
                        last_studied = completed_at
                    progress = LearningProgress(
                        student_id=enrollment.student_id,
                        chapter_id=chapter.id,
                        progress_percent=100,
                        is_completed=True,
                        study_seconds=chapter.estimated_minutes * 60 + rng.randint(-300, 900),
                        completed_at=completed_at,
                        last_studied_at=last_studied,
                        created_at=enrollment.enrolled_at,
                        updated_at=last_studied,
                    )
                    db.add(progress)
                elif index == completed_count and completed_count < total:
                    percent = rng.randint(15, 85)
                    studied_at = now - timedelta(days=rng.uniform(0, 2)) if is_demo else now - timedelta(
                        days=rng.uniform(0, 10)
                    )
                    progress = LearningProgress(
                        student_id=enrollment.student_id,
                        chapter_id=chapter.id,
                        progress_percent=percent,
                        is_completed=False,
                        study_seconds=int(chapter.estimated_minutes * 60 * percent / 100),
                        completed_at=None,
                        last_studied_at=studied_at,
                        created_at=enrollment.enrolled_at,
                        updated_at=studied_at,
                    )
                    db.add(progress)
            if completed_count >= total:
                enrollment.status = "completed"
        db.flush()

        # ---------- 作业提交 ----------
        submissions = []
        enrollment_by_course = {}
        for enrollment, course, _chapters in enrollments:
            enrollment_by_course.setdefault(course.id, []).append(enrollment)

        for course in published_courses:
            course_enrollments = enrollment_by_course.get(course.id, [])
            for assignment in course_assignments[course.id]:
                is_past = assignment.deadline < now
                eligible = [e for e in course_enrollments if e.enrolled_at < assignment.deadline]
                if not eligible:
                    continue
                if is_past:
                    sample = rng.sample(eligible, int(len(eligible) * 0.55)) if eligible else []
                else:
                    sample = rng.sample(eligible, max(1, int(len(eligible) * 0.15)))

                for enrollment in sample:
                    if enrollment.student_id == demo_student.id:
                        continue
                    if is_past:
                        submitted_at = assignment.deadline - timedelta(hours=rng.randint(1, 72))
                        if rng.random() < 0.1:
                            submitted_at = assignment.deadline + timedelta(hours=rng.randint(1, 30))
                            status = "late"
                        else:
                            status = "graded" if rng.random() < 0.8 else "submitted"
                    else:
                        submitted_at = now - timedelta(days=rng.uniform(0.5, 5))
                        status = "submitted"

                    submission = Submission(
                        assignment_id=assignment.id,
                        student_id=enrollment.student_id,
                        content="已完成作业，提交代码与实验记录。",
                        submitted_at=submitted_at,
                        status=status,
                    )
                    if status == "graded":
                        score = rng.randint(65, 98)
                        submission.score = float(score)
                        submission.feedback = "思路清晰，边界情况考虑较完整，建议补充复杂度分析。"
                        submission.graded_at = min(submitted_at + timedelta(days=2), now)
                    db.add(submission)
                    submissions.append(submission)

        # 演示学生的固定业务场景
        def find_assignment(slug, past):
            for assignment in course_assignments[courses[slug].id]:
                if (assignment.deadline < now) == past:
                    return assignment
            return None

        python_past = find_assignment("python", True)
        os_past = find_assignment("os", True)
        dataviz_past = find_assignment("data-viz", True)

        for assignment, score, days_ago in (
            (python_past, 88, 6),
            (os_past, 92, 20),
        ):
            if assignment is None:
                continue
            submitted_at = assignment.deadline - timedelta(days=1)
            db.add(
                Submission(
                    assignment_id=assignment.id,
                    student_id=demo_student.id,
                    content="提交作业文档与源码，并附个人实验记录。",
                    submitted_at=submitted_at,
                    score=float(score),
                    feedback="完成度高，实验过程记录完整，继续保持。",
                    graded_at=min(submitted_at + timedelta(days=2), now),
                    status="graded",
                )
            )

        if dataviz_past is not None:
            db.add(
                Submission(
                    assignment_id=dataviz_past.id,
                    student_id=demo_student.id,
                    content="已完成数据清洗与探索性分析，等待老师批改。",
                    submitted_at=now - timedelta(days=2),
                    status="submitted",
                )
            )
        db.flush()

        # ---------- 正式成绩 ----------
        grades = []
        completed_enrollments = [e for e, _c, _ch in enrollments if e.status == "completed"]
        for enrollment in completed_enrollments:
            if enrollment.student_id == demo_student.id and enrollment.course_id == courses["os"].id:
                usual, final = 88.0, 92.0
            else:
                usual = float(rng.randint(70, 95))
                final = float(rng.randint(70, 95))
            total = round(0.4 * usual + 0.6 * final, 1)
            grade = Grade(
                student_id=enrollment.student_id,
                course_id=enrollment.course_id,
                usual_score=usual,
                final_score=final,
                total_score=total,
                grade_level=grade_level(total),
                published_at=now - timedelta(days=rng.randint(1, 20)),
                created_at=now - timedelta(days=rng.randint(21, 30)),
                updated_at=now - timedelta(days=rng.randint(1, 20)),
            )
            db.add(grade)
            grades.append(grade)
        db.flush()

        # ---------- 学习行为日志 ----------
        logs = []
        window_start_limit = now - timedelta(days=30)
        for enrollment, course, _chapters in enrollments:
            chapters = course_chapters[course.id]
            completed_chapters = [
                p.chapter_id
                for p in db.query(LearningProgress)
                .filter(
                    LearningProgress.student_id == enrollment.student_id,
                    LearningProgress.is_completed.is_(True),
                    LearningProgress.chapter_id.in_([c.id for c in chapters]),
                )
                .all()
            ]
            start = max(enrollment.enrolled_at, window_start_limit)
            if start >= now:
                start = now - timedelta(hours=6)
            count = rng.randint(16, 34)
            for _ in range(count):
                action = weighted_choice(rng, STUDY_ACTIONS)
                chapter = rng.choice(chapters)
                if action == "complete_chapter" and completed_chapters:
                    chapter_id = rng.choice(completed_chapters)
                else:
                    chapter_id = chapter.id
                low, high = ACTION_DURATION[action]
                created_at = start + timedelta(
                    seconds=rng.uniform(0, max((now - start).total_seconds(), 60))
                )
                duration = rng.randint(low, high)
                logs.append(
                    LearningLog(
                        student_id=enrollment.student_id,
                        course_id=course.id,
                        chapter_id=chapter_id,
                        action_type=action,
                        duration_seconds=duration,
                        created_at=created_at,
                        started_at=created_at - timedelta(seconds=duration),
                        ended_at=created_at,
                    )
                )

        # 演示学生最近 7 天保证每天都有有效学习记录，使趋势图不为空
        demo_active_courses = [
            courses[slug] for slug, _count, status in DEMO_STUDENT_COURSES if status == "active"
        ]
        for day_offset in range(7):
            day_start = (now - timedelta(days=day_offset)).replace(hour=9, minute=0, second=0, microsecond=0)
            for _ in range(rng.randint(1, 2)):
                course = rng.choice(demo_active_courses)
                chapter = rng.choice(course_chapters[course.id])
                created_at = day_start + timedelta(minutes=rng.randint(0, 600))
                if created_at > now:
                    created_at = now - timedelta(minutes=rng.randint(5, 60))
                duration = rng.randint(900, 2400)
                logs.append(
                    LearningLog(
                        student_id=demo_student.id,
                        course_id=course.id,
                        chapter_id=chapter.id,
                        action_type="study",
                        duration_seconds=duration,
                        created_at=created_at,
                        started_at=created_at - timedelta(seconds=duration),
                        ended_at=created_at,
                    )
                )

        for log in logs:
            db.add(log)
        db.flush()

        counts = {
            "users": db.query(User).count(),
            "categories": db.query(Category).count(),
            "courses": db.query(Course).count(),
            "chapters": db.query(Chapter).count(),
            "enrollments": db.query(Enrollment).count(),
            "learning_progress": db.query(LearningProgress).count(),
            "learning_logs": db.query(LearningLog).count(),
            "assignments": db.query(Assignment).count(),
            "submissions": db.query(Submission).count(),
            "grades": db.query(Grade).count(),
        }
        db.commit()

        MARKER_FILE.parent.mkdir(parents=True, exist_ok=True)
        MARKER_FILE.write_text(
            json.dumps(
                {
                    "seeded_at": now.strftime("%Y-%m-%d %H:%M:%S"),
                    "seed": SEED,
                    "counts": counts,
                    "note": "模拟演示数据，仅用于本地演示",
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print("演示数据初始化完成：")
        for key, value in counts.items():
            print("  %-18s %s" % (key, value))
        return counts
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description="初始化 EduAI 演示数据")
    parser.add_argument("--force", action="store_true", help="清空本地演示数据库后重新生成")
    args = parser.parse_args()
    print("数据库：%s" % settings.DATABASE_URL)
    seed_demo_data(force=args.force)


if __name__ == "__main__":
    main()
