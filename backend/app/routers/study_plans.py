"""M6 个性化学习计划 + M4 学习行为分析路由。"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_student, require_teacher
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services import analytics_service, study_plan_service

router = APIRouter(tags=["学习计划与分析"])


@router.get("/student/study-plan", response_model=ApiResponse[dict])
def my_study_plan(
    daily_minutes: int = Query(study_plan_service.DEFAULT_DAILY_MINUTES, ge=10, le=600),
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    recommended = []
    try:
        from app.services.recommendation_service import recommend_courses

        recommended = [item["course_id"] for item in
                       recommend_courses(db, current_user, 5)["items"]]
    except Exception:
        recommended = []
    return ApiResponse(data=study_plan_service.build_plan(
        db, current_user, daily_minutes, recommended_courses=recommended))


@router.get("/student/analytics", response_model=ApiResponse[dict])
def student_analytics(
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=analytics_service.student_analytics(db, current_user))


@router.get("/teacher/courses/{course_id}/analytics", response_model=ApiResponse[dict])
def teacher_course_analytics(
    course_id: int,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=analytics_service.teacher_course_analytics(db, current_user, course_id))
