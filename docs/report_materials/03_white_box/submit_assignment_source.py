# -*- coding: utf-8 -*-
"""submit_assignment() 原样摘录及其依赖的辅助函数。

来源：backend/app/services/submission_service.py
- 第 26 行：常量 MAX_CONTENT_LENGTH
- 第 29-75 行：_is_late / _serialize / _enrollment / _published_assignment / validate_content
- 第 78-126 行：submit_assignment（白盒测试对象）

代码逐字复制，未做任何改写；为便于阅读按原顺序拼接。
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
