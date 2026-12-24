"""M8 正式成绩管理。

总评 = 平时成绩 × 0.4 + 期末成绩 × 0.6，使用 Decimal 计算并保留两位小数，
等级按“最终舍入后的总评成绩”划分：

    90 <= score <= 100 : excellent
    80 <= score < 90   : good
    70 <= score < 80   : medium
    0  <= score < 70   : poor

正式成绩与 AI 预测成绩完全隔离：预测服务从不读取/写入本模块以外的成绩数据，
本模块也从不调用模型。
"""

from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.assessment import Assignment, Grade, Submission
from app.models.course import Course, Enrollment
from app.models.user import User
from app.utils.labels import GRADE_LEVEL_LABELS

USUAL_WEIGHT = Decimal("0.4")
FINAL_WEIGHT = Decimal("0.6")


def _to_decimal(value: float) -> Decimal:
    return Decimal(str(value))


def calculate_final_score(usual_score: float, final_score: float) -> float:
    """纯函数：总评 = 平时 × 0.4 + 期末 × 0.6，四舍五入保留两位小数。"""
    if usual_score is None or final_score is None:
        raise ValueError("平时成绩和期末成绩都必须提供")
    usual = _to_decimal(usual_score)
    final = _to_decimal(final_score)
    if not (Decimal("0") <= usual <= Decimal("100")):
        raise ValueError("平时成绩必须在 0 到 100 之间")
    if not (Decimal("0") <= final <= Decimal("100")):
        raise ValueError("期末成绩必须在 0 到 100 之间")
    total = usual * USUAL_WEIGHT + final * FINAL_WEIGHT
    return float(total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def get_grade_level(score: float) -> str:
    """纯函数：根据（已舍入的）总评成绩返回等级代码。"""
    if score is None:
        return None
    value = _to_decimal(score).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if value >= Decimal("90"):
        return "excellent"
    if value >= Decimal("80"):
        return "good"
    if value >= Decimal("70"):
        return "medium"
    return "poor"


def calculate_assignment_average(db: Session, student_id: int, course_id: int) -> Optional[float]:
    """作业平均分（百分制参考值）：每份已批改作业 score/total_score×100 后等权平均。

    未批改作业不进入平均；没有已批改作业时返回 None（不解释为 0 分）。
    """
    rows = (
        db.query(Submission.score, Assignment.total_score)
        .join(Assignment, Assignment.id == Submission.assignment_id)
        .filter(Submission.student_id == student_id, Assignment.course_id == course_id,
                Submission.status == "graded", Submission.score.isnot(None),
                Assignment.total_score > 0)
        .all()
    )
    if not rows:
        return None
    normalized = [float(score) / float(total) * 100.0 for score, total in rows]
    return round(sum(normalized) / len(normalized), 2)


def _owned_course(db: Session, user: User, course_id: int) -> Course:
    course = db.query(Course).filter(Course.id == course_id).first()
    if course is None:
        raise AppError("课程不存在", 404)
    if user.role != "admin" and course.teacher_id != user.id:
        raise AppError("无权管理该课程的成绩", 403)
    return course


def _enrolled(db: Session, student_id: int, course_id: int) -> None:
    exists = db.query(Enrollment.id).filter(
        Enrollment.student_id == student_id, Enrollment.course_id == course_id,
        Enrollment.status != "dropped").first()
    if exists is None:
        raise AppError("该学生未选修此课程", 409)


def _serialize(db: Session, grade: Grade, users: Dict[int, User], courses: Dict[int, Course]) -> Dict:
    student = users.get(grade.student_id)
    course = courses.get(grade.course_id)
    return {
        "id": grade.id, "student_id": grade.student_id,
        "student_name": (student.real_name or student.username) if student else "",
        "course_id": grade.course_id, "course_title": course.title if course else "",
        "usual_score": grade.usual_score, "final_score": grade.final_score,
        "total_score": grade.total_score, "grade_level": grade.grade_level,
        "grade_level_label": GRADE_LEVEL_LABELS.get(grade.grade_level) if grade.grade_level else None,
        "published": grade.published_at is not None,
        "published_at": grade.published_at.strftime("%Y-%m-%d %H:%M") if grade.published_at else None,
        "assignment_average": calculate_assignment_average(db, grade.student_id, grade.course_id),
    }


def save_grade_draft(db: Session, user: User, student_id: int, course_id: int,
                     usual_score: Optional[float], final_score: Optional[float]) -> Dict:
    """保存成绩草稿：允许只录入部分成绩；已发布的成绩不允许修改。"""
    _owned_course(db, user, course_id)
    _enrolled(db, student_id, course_id)
    grade = db.query(Grade).filter(Grade.student_id == student_id,
                                  Grade.course_id == course_id).first()
    if grade is not None and grade.published_at is not None:
        raise AppError("成绩已发布，不能修改", 409)
    total = None
    level = None
    if usual_score is not None and final_score is not None:
        total = calculate_final_score(usual_score, final_score)
        level = get_grade_level(total)
    if grade is None:
        grade = Grade(student_id=student_id, course_id=course_id)
        db.add(grade)
    grade.usual_score = usual_score
    grade.final_score = final_score
    grade.total_score = total
    grade.grade_level = level
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError("成绩记录已存在，请刷新后重试", 409)
    db.refresh(grade)
    users = {student_id: db.get(User, student_id)}
    courses = {course_id: db.get(Course, course_id)}
    return _serialize(db, grade, users, courses)


def publish_grade(db: Session, user: User, student_id: int, course_id: int) -> Dict:
    """发布正式成绩：必须同时具备合法的平时与期末成绩。"""
    from datetime import datetime

    _owned_course(db, user, course_id)
    grade = db.query(Grade).filter(Grade.student_id == student_id,
                                  Grade.course_id == course_id).first()
    if grade is None:
        raise AppError("成绩记录不存在", 404)
    if grade.published_at is not None:
        raise AppError("成绩已经发布", 409)
    if grade.usual_score is None or grade.final_score is None:
        raise AppError("平时成绩和期末成绩都必须录入后才能发布", 409)
    for value, name in ((grade.usual_score, "平时成绩"), (grade.final_score, "期末成绩")):
        if not 0 <= value <= 100:
            raise AppError("%s必须在 0 到 100 之间" % name, 422)
    grade.total_score = calculate_final_score(grade.usual_score, grade.final_score)
    grade.grade_level = get_grade_level(grade.total_score)
    grade.published_at = datetime.now()
    db.commit()
    db.refresh(grade)
    users = {student_id: db.get(User, student_id)}
    courses = {course_id: db.get(Course, course_id)}
    return _serialize(db, grade, users, courses)


def list_course_grades(db: Session, user: User, course_id: int) -> Dict:
    course = _owned_course(db, user, course_id)
    enrollments = db.query(Enrollment).filter(
        Enrollment.course_id == course_id, Enrollment.status != "dropped").all()
    student_ids = [row.student_id for row in enrollments]
    users = {u.id: u for u in db.query(User).filter(User.id.in_(student_ids)).all()} if student_ids else {}
    grades = {g.student_id: g for g in db.query(Grade).filter(
        Grade.course_id == course_id, Grade.student_id.in_(student_ids)).all()} if student_ids else {}
    items = []
    for student_id in student_ids:
        grade = grades.get(student_id)
        if grade is not None:
            items.append(_serialize(db, grade, users, {course_id: course}))
        else:
            student = users.get(student_id)
            items.append({
                "id": 0, "student_id": student_id,
                "student_name": (student.real_name or student.username) if student else "",
                "course_id": course_id, "course_title": course.title,
                "usual_score": None, "final_score": None, "total_score": None,
                "grade_level": None, "grade_level_label": None, "published": False,
                "published_at": None,
                "assignment_average": calculate_assignment_average(db, student_id, course_id),
            })
    return {"items": items, "statistics": get_course_grade_statistics(db, course_id)}


def get_course_grade_statistics(db: Session, course_id: int) -> Dict:
    course = db.query(Course).filter(Course.id == course_id).first()
    published = db.query(Grade).filter(Grade.course_id == course_id,
                                      Grade.published_at.isnot(None)).all()
    totals = [g.total_score for g in published if g.total_score is not None]
    distribution = {"excellent": 0, "good": 0, "medium": 0, "poor": 0}
    for grade in published:
        if grade.grade_level in distribution:
            distribution[grade.grade_level] += 1
    student_count = int(db.query(func.count(Enrollment.id)).filter(
        Enrollment.course_id == course_id, Enrollment.status != "dropped").scalar() or 0)
    return {
        "course_id": course_id, "course_title": course.title if course else "",
        "student_count": student_count, "published_count": len(published),
        "average": round(float(np_mean(totals)), 2) if totals else None,
        "highest": round(max(totals), 2) if totals else None,
        "lowest": round(min(totals), 2) if totals else None,
        "pass_rate": round(sum(1 for t in totals if t >= 60) / len(totals), 4) if totals else None,
        "distribution": distribution,
    }


def np_mean(values: List[float]) -> float:
    return sum(values) / len(values)


def get_my_grades(db: Session, student: User) -> List[Dict]:
    """学生只能看到自己已发布的正式成绩。"""
    rows = db.query(Grade, Course).join(Course, Course.id == Grade.course_id).filter(
        Grade.student_id == student.id, Grade.published_at.isnot(None)
    ).order_by(Grade.course_id).all()
    return [{
        "course_id": grade.course_id, "course_title": course.title,
        "usual_score": grade.usual_score, "final_score": grade.final_score,
        "total_score": grade.total_score, "grade_level": grade.grade_level,
        "grade_level_label": GRADE_LEVEL_LABELS.get(grade.grade_level) if grade.grade_level else None,
        "published_at": grade.published_at.strftime("%Y-%m-%d %H:%M") if grade.published_at else None,
    } for grade, course in rows]
