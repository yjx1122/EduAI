"""M4 学习行为分析：学生本人与教师本人课程的学习统计。

统计口径与模型特征定义一致（见 ml/data/feature_engineering.py）：
有效学习时长来自 learning_logs/learning_progress，作业指标只统计已发布作业与已批改提交。
"""

from collections import Counter
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.assessment import Assignment, Submission
from app.models.course import Chapter, Course, Enrollment
from app.models.learning import LearningLog, LearningProgress
from app.models.user import User


def _course_snapshot(db: Session, student_id: int, course: Course) -> Dict:
    now = datetime.now()
    chapter_ids = [row[0] for row in db.query(Chapter.id).filter(Chapter.course_id == course.id).all()]
    chapter_count = len(chapter_ids)
    logs = db.query(LearningLog).filter(
        LearningLog.student_id == student_id, LearningLog.course_id == course.id).all()
    total_minutes = sum(max(0, log.duration_seconds or 0) for log in logs) / 60.0
    recent_7 = sum(max(0, log.duration_seconds or 0) for log in logs
                   if (log.created_at or now) >= now - timedelta(days=7)) / 60.0
    active_days = len({(log.created_at or now).date() for log in logs})
    completed = 0
    if chapter_ids:
        completed = db.query(LearningProgress).filter(
            LearningProgress.student_id == student_id,
            LearningProgress.chapter_id.in_(chapter_ids),
            LearningProgress.is_completed.is_(True)).count()
    assignments = db.query(Assignment).filter(
        Assignment.course_id == course.id, Assignment.status != "draft").all()
    assignment_ids = [a.id for a in assignments]
    submissions = db.query(Submission).filter(
        Submission.student_id == student_id,
        Submission.assignment_id.in_(assignment_ids) if assignment_ids else False).all()
    submission_rate = (len(submissions) / len(assignments)) if assignments else None
    graded = [s for s in submissions if s.status == "graded" and s.score is not None]
    totals = {a.id: a.total_score for a in assignments}
    graded_scores = [s.score / totals[s.assignment_id] for s in graded if totals.get(s.assignment_id)]
    last_studied = max((log.created_at for log in logs if log.created_at), default=None)

    reminders: List[str] = []
    if chapter_count and completed / chapter_count < 0.3:
        reminders.append("本章程完成率较低，建议先完成未学习章节。")
    if recent_7 < 60:
        reminders.append("近 7 天有效学习不足 60 分钟，建议每天保持学习。")
    if assignments and (submission_rate or 0) < 0.5:
        reminders.append("有作业尚未提交，请及时完成。")
    if graded_scores and sum(graded_scores) / len(graded_scores) < 0.6:
        reminders.append("已批改作业得分偏低，建议复习相关知识点。")

    return {
        "course_id": course.id, "course_title": course.title,
        "total_study_minutes": round(total_minutes, 2),
        "recent_7d_minutes": round(recent_7, 2),
        "active_days": active_days,
        "chapter_count": chapter_count, "completed_chapters": completed,
        "chapter_completion_rate": round(completed / chapter_count, 4) if chapter_count else 0.0,
        "assignment_count": len(assignments),
        "submitted_assignments": len(submissions),
        "assignment_submission_rate": None if submission_rate is None else round(submission_rate, 4),
        "graded_assignment_average": round(sum(graded_scores) / len(graded_scores), 4) if graded_scores else None,
        "last_studied_at": last_studied.strftime("%Y-%m-%d %H:%M") if last_studied else None,
        "reminders": reminders,
    }


def _daily_trend(db: Session, student_id: int, course_ids: Optional[List[int]], days: int = 30) -> List[Dict]:
    since = datetime.now() - timedelta(days=days)
    query = db.query(LearningLog).filter(
        LearningLog.student_id == student_id, LearningLog.created_at >= since)
    if course_ids is not None:
        query = query.filter(LearningLog.course_id.in_(course_ids)) if course_ids else query.filter(False)
    buckets: Counter = Counter()
    for log in query.all():
        buckets[(log.created_at or datetime.now()).date().isoformat()] += max(0, log.duration_seconds or 0)
    today = datetime.now().date()
    return [{
        "date": (today - timedelta(days=offset)).isoformat(),
        "minutes": round(buckets[(today - timedelta(days=offset)).isoformat()] / 60.0, 2),
    } for offset in range(days - 1, -1, -1)]


def student_analytics(db: Session, student: User) -> Dict:
    courses = db.query(Course).join(Enrollment, Enrollment.course_id == Course.id).filter(
        Enrollment.student_id == student.id, Enrollment.status != "dropped").all()
    per_course = [_course_snapshot(db, student.id, course) for course in courses]
    trend = _daily_trend(db, student.id, [c.id for c in courses])
    return {
        "student_id": student.id, "student_name": student.real_name,
        "course_count": len(courses),
        "total_study_minutes": round(sum(c["total_study_minutes"] for c in per_course), 2),
        "recent_7d_minutes": round(sum(c["recent_7d_minutes"] for c in per_course), 2),
        "last_30d_trend": trend,
        "courses": per_course,
    }


def teacher_course_analytics(db: Session, teacher: User, course_id: int) -> Dict:
    course = db.query(Course).filter(Course.id == course_id).first()
    if course is None:
        raise AppError("课程不存在", 404)
    if teacher.role != "admin" and course.teacher_id != teacher.id:
        raise AppError("只能查看本人课程的学习数据", 403)
    enrollments = db.query(Enrollment).filter(
        Enrollment.course_id == course_id, Enrollment.status != "dropped").all()
    students = {u.id: u for u in db.query(User).filter(
        User.id.in_([e.student_id for e in enrollments])).all()} if enrollments else {}
    rows = []
    for enrollment in enrollments:
        student = students.get(enrollment.student_id)
        if student is None:
            continue
        snapshot = _course_snapshot(db, student.id, course)
        rows.append({"student_id": student.id,
                     "student_name": student.real_name or student.username,
                     **{k: snapshot[k] for k in (
                         "total_study_minutes", "recent_7d_minutes", "active_days",
                         "chapter_completion_rate", "assignment_submission_rate",
                         "graded_assignment_average", "last_studied_at", "reminders")}})
    return {"course_id": course.id, "course_title": course.title,
            "student_count": len(rows), "students": rows}
