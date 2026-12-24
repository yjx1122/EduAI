"""M8 正式成绩管理路由。"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_student, require_teacher
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.grade import GradePublishRequest, GradeUpsertRequest
from app.services import grade_service

router = APIRouter(tags=["正式成绩"])


@router.get("/teacher/courses/{course_id}/grades", response_model=ApiResponse[dict])
def course_grades(
    course_id: int,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=grade_service.list_course_grades(db, current_user, course_id))


@router.get("/teacher/courses/{course_id}/grades/statistics", response_model=ApiResponse[dict])
def course_grade_statistics(
    course_id: int,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    grade_service._owned_course(db, current_user, course_id)
    return ApiResponse(data=grade_service.get_course_grade_statistics(db, course_id))


@router.put("/teacher/grades", response_model=ApiResponse[dict])
def save_grade(
    payload: GradeUpsertRequest,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=grade_service.save_grade_draft(
        db, current_user, payload.student_id, payload.course_id, payload.usual_score, payload.final_score))


@router.post("/teacher/grades/publish", response_model=ApiResponse[dict])
def publish_grade(
    payload: GradePublishRequest,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=grade_service.publish_grade(db, current_user, payload.student_id, payload.course_id))


@router.get("/student/grades", response_model=ApiResponse[list])
def my_grades(
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=grade_service.get_my_grades(db, current_user))
