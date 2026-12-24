from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_student
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.course import MyCoursesData
from app.schemas.dashboard import StudentDashboardData
from app.services.student_service import get_my_courses, get_student_dashboard

router = APIRouter(prefix="/student", tags=["学生端"])


@router.get("/dashboard", response_model=ApiResponse[StudentDashboardData])
def student_dashboard(
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=get_student_dashboard(db, current_user))


@router.get("/courses", response_model=ApiResponse[MyCoursesData])
def student_courses(
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=get_my_courses(db, current_user))
