"""M7 作业管理路由：教师作业管理 + 学生作业查看。

只做参数校验与依赖注入，业务逻辑全部在 service 层。
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_student, require_teacher
from app.models.user import User
from app.schemas.assignment import (
    AssignmentCreateRequest,
    AssignmentItem,
    AssignmentStatistics,
    AssignmentUpdateRequest,
    SubmissionCreateRequest,
)
from app.schemas.common import ApiResponse
from app.services import assignment_service, submission_service

router = APIRouter(tags=["作业管理"])


# ---------------------------------------------------------------- 教师
@router.post("/teacher/assignments", response_model=ApiResponse[AssignmentItem])
def create_assignment(
    payload: AssignmentCreateRequest,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=assignment_service.create_assignment(db, current_user, payload))


@router.get("/teacher/assignments", response_model=ApiResponse[List[AssignmentItem]])
def list_assignments(
    course_id: Optional[int] = Query(None, ge=1),
    status: Optional[str] = Query(None, pattern="^(draft|published|closed)$"),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=assignment_service.list_assignments(db, current_user, course_id, status))


@router.get("/teacher/assignments/{assignment_id}", response_model=ApiResponse[AssignmentItem])
def get_assignment(
    assignment_id: int,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=assignment_service.get_assignment(db, current_user, assignment_id))


@router.patch("/teacher/assignments/{assignment_id}", response_model=ApiResponse[AssignmentItem])
def update_assignment(
    assignment_id: int,
    payload: AssignmentUpdateRequest,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=assignment_service.update_assignment(db, current_user, assignment_id, payload))


@router.post("/teacher/assignments/{assignment_id}/publish", response_model=ApiResponse[AssignmentItem])
def publish_assignment(
    assignment_id: int,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=assignment_service.publish_assignment(db, current_user, assignment_id))


@router.post("/teacher/assignments/{assignment_id}/close", response_model=ApiResponse[AssignmentItem])
def close_assignment(
    assignment_id: int,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=assignment_service.close_assignment(db, current_user, assignment_id))


@router.get("/teacher/assignments/{assignment_id}/statistics",
            response_model=ApiResponse[AssignmentStatistics])
def assignment_statistics(
    assignment_id: int,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=assignment_service.get_assignment_statistics(db, current_user, assignment_id))


@router.get("/teacher/assignments/{assignment_id}/submissions", response_model=ApiResponse[list])
def list_submissions(
    assignment_id: int,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=submission_service.list_submissions(db, current_user, assignment_id))


# ---------------------------------------------------------------- 学生
@router.get("/student/courses/{course_id}/assignments", response_model=ApiResponse[list])
def student_assignments(
    course_id: int,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=submission_service.student_assignments(db, current_user, course_id))


@router.post("/student/assignments/{assignment_id}/submissions", response_model=ApiResponse[dict])
def submit(
    assignment_id: int,
    payload: SubmissionCreateRequest,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=submission_service.submit_assignment(db, current_user, assignment_id, payload.content))


@router.get("/student/assignments/{assignment_id}/submission", response_model=ApiResponse[dict])
def my_submission(
    assignment_id: int,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=submission_service.get_my_submission(db, current_user, assignment_id))


@router.get("/student/submissions", response_model=ApiResponse[list])
def my_submissions(
    course_id: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != "student":
        from app.core.exceptions import AppError

        raise AppError("仅学生可查看个人提交记录", 403)
    return ApiResponse(data=submission_service.list_my_submissions(db, current_user, course_id))
