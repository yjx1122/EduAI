"""M7 教师作业管理：创建、编辑草稿、发布、关闭、统计、批改。

权限规则：
- 教师只能管理本人负责课程的作业；管理员不受此限制。
- 已产生提交记录的作业不物理删除，只允许关闭（保护历史数据）。
- 状态流转：draft -> published -> closed，关闭后不可再发布。
"""

from datetime import datetime
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.assessment import Assignment, Submission
from app.models.course import Course, Enrollment
from app.models.user import User
from app.schemas.assignment import AssignmentCreateRequest, AssignmentStatistics, AssignmentUpdateRequest
from app.utils.labels import ASSIGNMENT_STATUS_LABELS


def parse_deadline(value: str) -> datetime:
    """统一解析截止时间（ISO 8601，允许带时区），存储为无时区的服务器本地时间。"""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise AppError("截止时间格式不正确，请使用 ISO 8601 格式", 422)
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def _owned_course(db: Session, user: User, course_id: int) -> Course:
    course = db.query(Course).filter(Course.id == course_id).first()
    if course is None:
        raise AppError("课程不存在", 404)
    if user.role != "admin" and course.teacher_id != user.id:
        raise AppError("无权管理该课程的作业", 403)
    return course


def _owned_assignment(db: Session, user: User, assignment_id: int) -> Assignment:
    assignment = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if assignment is None:
        raise AppError("作业不存在", 404)
    course = db.query(Course).filter(Course.id == assignment.course_id).first()
    if course is None:
        raise AppError("作业所属课程不存在", 404)
    if user.role != "admin" and course.teacher_id != user.id:
        raise AppError("无权管理该作业", 403)
    return assignment


def _serialize(db: Session, assignment: Assignment, with_counts: bool = True) -> Dict:
    course = db.query(Course).filter(Course.id == assignment.course_id).first()
    item = {
        "id": assignment.id, "course_id": assignment.course_id,
        "course_title": course.title if course else "",
        "title": assignment.title, "description": assignment.description,
        "total_score": assignment.total_score,
        "deadline": assignment.deadline.strftime("%Y-%m-%d %H:%M:%S"),
        "status": assignment.status,
        "status_label": ASSIGNMENT_STATUS_LABELS.get(assignment.status, assignment.status),
        "created_at": assignment.created_at.strftime("%Y-%m-%d %H:%M"),
        "updated_at": assignment.updated_at.strftime("%Y-%m-%d %H:%M"),
    }
    if with_counts:
        item["submission_count"] = int(db.query(func.count(Submission.id))
                                       .filter(Submission.assignment_id == assignment.id).scalar() or 0)
        item["graded_count"] = int(db.query(func.count(Submission.id))
                                   .filter(Submission.assignment_id == assignment.id,
                                           Submission.status == "graded").scalar() or 0)
        item["enrolled_count"] = int(db.query(func.count(Enrollment.id))
                                     .filter(Enrollment.course_id == assignment.course_id,
                                             Enrollment.status != "dropped").scalar() or 0)
    return item


def create_assignment(db: Session, user: User, payload: AssignmentCreateRequest) -> Dict:
    _owned_course(db, user, payload.course_id)
    deadline = parse_deadline(payload.deadline)
    assignment = Assignment(
        course_id=payload.course_id, title=payload.title.strip(),
        description=payload.description, total_score=payload.total_score,
        deadline=deadline, status="draft", created_at=datetime.now(), updated_at=datetime.now(),
    )
    db.add(assignment)
    db.commit()
    db.refresh(assignment)
    return _serialize(db, assignment)


def update_assignment(db: Session, user: User, assignment_id: int,
                      payload: AssignmentUpdateRequest) -> Dict:
    assignment = _owned_assignment(db, user, assignment_id)
    if assignment.status == "closed":
        raise AppError("作业已关闭，不能再编辑", 409)
    if assignment.status == "published" and any(
            value is not None for value in (payload.title, payload.deadline, payload.total_score)):
        has_submissions = db.query(Submission.id).filter(
            Submission.assignment_id == assignment.id).first() is not None
        if has_submissions:
            raise AppError("作业已有学生提交，仅可修改说明文字", 409)
    if payload.title is not None:
        assignment.title = payload.title.strip()
    if payload.description is not None:
        assignment.description = payload.description
    if payload.total_score is not None:
        assignment.total_score = payload.total_score
    if payload.deadline is not None:
        assignment.deadline = parse_deadline(payload.deadline)
    assignment.updated_at = datetime.now()
    db.commit()
    db.refresh(assignment)
    return _serialize(db, assignment)


def publish_assignment(db: Session, user: User, assignment_id: int) -> Dict:
    assignment = _owned_assignment(db, user, assignment_id)
    if assignment.status == "published":
        raise AppError("作业已经发布", 409)
    if assignment.status == "closed":
        raise AppError("作业已关闭，不能重新发布", 409)
    if not assignment.title.strip():
        raise AppError("作业标题不能为空", 422)
    assignment.status = "published"
    assignment.updated_at = datetime.now()
    db.commit()
    db.refresh(assignment)
    return _serialize(db, assignment)


def close_assignment(db: Session, user: User, assignment_id: int) -> Dict:
    assignment = _owned_assignment(db, user, assignment_id)
    if assignment.status == "closed":
        raise AppError("作业已经关闭", 409)
    if assignment.status == "draft":
        raise AppError("草稿作业无需关闭", 409)
    assignment.status = "closed"
    assignment.updated_at = datetime.now()
    db.commit()
    db.refresh(assignment)
    return _serialize(db, assignment)


def list_assignments(db: Session, user: User, course_id: Optional[int] = None,
                     status: Optional[str] = None) -> List[Dict]:
    query = db.query(Assignment).join(Course, Course.id == Assignment.course_id)
    if user.role != "admin":
        query = query.filter(Course.teacher_id == user.id)
    if course_id:
        query = query.filter(Assignment.course_id == course_id)
    if status:
        query = query.filter(Assignment.status == status)
    rows = query.order_by(Assignment.created_at.desc(), Assignment.id.desc()).all()
    return [_serialize(db, row) for row in rows]


def get_assignment(db: Session, user: User, assignment_id: int) -> Dict:
    assignment = _owned_assignment(db, user, assignment_id)
    return _serialize(db, assignment)


def get_assignment_statistics(db: Session, user: User, assignment_id: int) -> AssignmentStatistics:
    assignment = _owned_assignment(db, user, assignment_id)
    enrolled = db.query(Enrollment).filter(
        Enrollment.course_id == assignment.course_id, Enrollment.status != "dropped").all()
    enrolled_ids = [row.student_id for row in enrolled]
    submissions = db.query(Submission).filter(Submission.assignment_id == assignment.id).all()
    submitted_ids = {row.student_id for row in submissions}
    not_submitted = []
    if enrolled_ids:
        users = db.query(User).filter(User.id.in_(enrolled_ids)).all()
        names = {user.id: user.real_name or user.username for user in users}
        not_submitted = sorted(names[sid] for sid in enrolled_ids if sid not in submitted_ids)
    graded = [row for row in submissions if row.status == "graded" and row.score is not None]
    graded_scores = [row.score for row in graded]
    return AssignmentStatistics(
        assignment_id=assignment.id,
        enrolled_count=len(enrolled_ids),
        submitted_count=len(submissions),
        not_submitted=not_submitted,
        submission_rate=round(len(submissions) / len(enrolled_ids), 4) if enrolled_ids else 0.0,
        average_score=round(float(sum(graded_scores)) / len(graded_scores), 2) if graded_scores else None,
        highest_score=round(max(graded_scores), 2) if graded_scores else None,
        lowest_score=round(min(graded_scores), 2) if graded_scores else None,
        graded_count=len(graded),
    )
