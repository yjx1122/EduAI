"""M7 学生作业提交与教师批改。

核心规则（后端强制执行，不只依赖前端）：
1. 必须登录且为已选课的学生。
2. 作业必须存在、已发布且属于学生已选课程。
3. 提交内容去空白后非空，最长 5000 字符。
4. 恰好等于截止时间视为准时；晚于截止时间但作业未关闭标记为迟交；已关闭拒绝。
5. 已批改的提交不能再修改（409）。
6. 同一学生同一作业只有一条提交记录（数据库 UNIQUE 约束兜底）。
7. 并发重复提交通过唯一约束 + IntegrityError 回退为“更新已有记录”处理。
"""

from datetime import datetime
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.assessment import Assignment, Submission
from app.models.course import Course, Enrollment
from app.models.user import User
from app.utils.labels import ASSIGNMENT_STATUS_LABELS, SUBMISSION_STATUS_LABELS

MAX_CONTENT_LENGTH = 5000


def _is_late(now: datetime, deadline: datetime) -> bool:
    """恰好等于截止时间视为准时。"""
    return now > deadline


def _serialize(submission: Submission, assignment: Optional[Assignment] = None) -> Dict:
    return {
        "id": submission.id,
        "assignment_id": submission.assignment_id,
        "assignment_title": assignment.title if assignment else "",
        "student_id": submission.student_id,
        "content": submission.content or "",
        "submitted_at": submission.submitted_at.strftime("%Y-%m-%d %H:%M:%S"),
        "status": submission.status,
        "status_label": SUBMISSION_STATUS_LABELS.get(submission.status, submission.status),
        "is_late": submission.status == "late",
        "score": submission.score,
        "feedback": submission.feedback,
        "graded_at": submission.graded_at.strftime("%Y-%m-%d %H:%M") if submission.graded_at else None,
    }


def _enrollment(db: Session, student_id: int, course_id: int) -> Enrollment:
    enrollment = db.query(Enrollment).filter(
        Enrollment.student_id == student_id, Enrollment.course_id == course_id,
        Enrollment.status != "dropped").first()
    if enrollment is None:
        raise AppError("你尚未选修该课程", 403)
    return enrollment


def _published_assignment(db: Session, assignment_id: int) -> Assignment:
    assignment = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if assignment is None:
        raise AppError("作业不存在", 404)
    if assignment.status == "draft":
        raise AppError("作业尚未发布", 409)
    return assignment


def validate_content(content: str) -> str:
    text = (content or "").strip()
    if not text:
        raise AppError("提交内容不能为空", 422)
    if len(content) > MAX_CONTENT_LENGTH:
        raise AppError("提交内容不能超过 %d 个字符" % MAX_CONTENT_LENGTH, 422)
    return text


def submit_assignment(db: Session, student: User, assignment_id: int, content: str,
                      now: Optional[datetime] = None) -> Dict:
    """学生提交作业（核心白盒测试函数）。"""
    now = now or datetime.now()
    assignment = _published_assignment(db, assignment_id)
    _enrollment(db, student.id, assignment.course_id)
    if assignment.status == "closed":
        raise AppError("作业已关闭，不能提交", 409)
    text = validate_content(content)

    late = _is_late(now, assignment.deadline)
    new_status = "late" if late else "submitted"

    existing = db.query(Submission).filter(
        Submission.assignment_id == assignment_id, Submission.student_id == student.id).first()
    if existing is not None:
        if existing.status == "graded":
            raise AppError("作业已批改，不能再修改提交", 409)
        existing.content = text
        existing.submitted_at = now
        existing.status = new_status
        db.commit()
        db.refresh(existing)
        return _serialize(existing, assignment)

    submission = Submission(
        assignment_id=assignment_id, student_id=student.id, content=text,
        submitted_at=now, status=new_status,
    )
    db.add(submission)
    try:
        db.commit()
    except IntegrityError:
        # 并发首次提交：另一个请求已经插入，回退为更新那条记录。
        db.rollback()
        current = db.query(Submission).filter(
            Submission.assignment_id == assignment_id, Submission.student_id == student.id).first()
        if current is None:
            raise AppError("提交失败，请重试", 409)
        if current.status == "graded":
            raise AppError("作业已批改，不能再修改提交", 409)
        current.content = text
        current.submitted_at = now
        current.status = new_status
        db.commit()
        db.refresh(current)
        return _serialize(current, assignment)
    db.refresh(submission)
    return _serialize(submission, assignment)


def list_my_submissions(db: Session, student: User, course_id: Optional[int] = None) -> List[Dict]:
    query = db.query(Submission, Assignment).join(Assignment, Assignment.id == Submission.assignment_id)
    query = query.filter(Submission.student_id == student.id)
    if course_id:
        query = query.filter(Assignment.course_id == course_id)
    return [_serialize(submission, assignment)
            for submission, assignment in query.order_by(Submission.submitted_at.desc()).all()]


def get_my_submission(db: Session, student: User, assignment_id: int) -> Dict:
    row = db.query(Submission, Assignment).join(
        Assignment, Assignment.id == Submission.assignment_id).filter(
        Submission.assignment_id == assignment_id, Submission.student_id == student.id).first()
    if row is None:
        raise AppError("你还没有提交该作业", 404)
    return _serialize(row[0], row[1])


def student_assignments(db: Session, student: User, course_id: int) -> List[Dict]:
    """学生查看已选课程中已发布/已关闭的作业及自己的提交状态。"""
    _enrollment(db, student.id, course_id)
    rows = db.query(Assignment).filter(
        Assignment.course_id == course_id, Assignment.status != "draft"
    ).order_by(Assignment.deadline.asc()).all()
    mine = {s.assignment_id: s for s in db.query(Submission).filter(
        Submission.student_id == student.id,
        Submission.assignment_id.in_([r.id for r in rows]) if rows else False).all()}
    now = datetime.now()
    result = []
    for assignment in rows:
        submission = mine.get(assignment.id)
        result.append({
            "id": assignment.id, "title": assignment.title, "description": assignment.description,
            "total_score": assignment.total_score,
            "deadline": assignment.deadline.strftime("%Y-%m-%d %H:%M:%S"),
            "status": assignment.status,
            "status_label": ASSIGNMENT_STATUS_LABELS.get(assignment.status, assignment.status),
            "is_overdue": now > assignment.deadline,
            "my_submission": _serialize(submission, assignment) if submission else None,
        })
    return result


def list_submissions(db: Session, teacher: User, assignment_id: int) -> List[Dict]:
    from app.services.assignment_service import _owned_assignment

    _owned_assignment(db, teacher, assignment_id)
    rows = db.query(Submission, User).join(User, User.id == Submission.student_id).filter(
        Submission.assignment_id == assignment_id).order_by(Submission.submitted_at.asc()).all()
    result = []
    for submission, user in rows:
        item = _serialize(submission)
        item["student_name"] = user.real_name or user.username
        result.append(item)
    return result


def grade_submission(db: Session, teacher: User, submission_id: int, score: float,
                     feedback: Optional[str] = None) -> Dict:
    """教师批改：校验课程归属、分数有限且 0 <= score <= total_score。"""
    import math

    from app.services.assignment_service import _owned_assignment

    submission = db.query(Submission).filter(Submission.id == submission_id).first()
    if submission is None:
        raise AppError("提交记录不存在", 404)
    assignment = _owned_assignment(db, teacher, submission.assignment_id)
    if score is None or not math.isfinite(float(score)):
        raise AppError("分数必须是有限数值", 422)
    if score < 0 or score > assignment.total_score:
        raise AppError("分数必须在 0 到 %d 之间" % assignment.total_score, 422)
    if feedback is not None and len(feedback) > 1000:
        raise AppError("评语不能超过 1000 个字符", 422)

    try:
        # 条件更新：只有尚未批改的记录会被更新，并发批改不会互相覆盖。
        updated = (
            db.query(Submission)
            .filter(Submission.id == submission_id, Submission.status != "graded")
            .update({
                Submission.score: float(score),
                Submission.feedback: feedback,
                Submission.status: "graded",
                Submission.graded_at: datetime.now(),
            }, synchronize_session=False)
        )
        if updated == 0:
            db.rollback()
            raise AppError("作业已经批改过，请刷新后查看", 409)
        db.commit()
    except AppError:
        raise
    except Exception:
        db.rollback()
        raise
    db.refresh(submission)
    return _serialize(submission, assignment)
