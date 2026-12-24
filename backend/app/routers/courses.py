from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_student
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.course import CategoryOut, CourseDetailOut, CourseListData, EnrollResult
from app.services.course_service import (
    drop_course,
    enroll_course,
    get_course_detail,
    list_categories,
    list_courses,
)

router = APIRouter(tags=["课程"])


@router.get("/categories", response_model=ApiResponse[List[CategoryOut]])
def categories(db: Session = Depends(get_db)):
    return ApiResponse(data=[CategoryOut.model_validate(c) for c in list_categories(db)])


@router.get("/courses", response_model=ApiResponse[CourseListData])
def courses(
    page: int = Query(1, ge=1),
    page_size: int = Query(9, ge=1, le=24),
    keyword: Optional[str] = Query(None, max_length=64),
    category_id: Optional[int] = Query(None, ge=1),
    difficulty: Optional[str] = Query(None),
    sort: str = Query("comprehensive"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ApiResponse(
        data=list_courses(db, current_user, page, page_size, keyword, category_id, difficulty, sort)
    )


@router.get("/courses/{course_id}", response_model=ApiResponse[CourseDetailOut])
def course_detail(
    course_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=get_course_detail(db, current_user, course_id))


@router.post("/courses/{course_id}/enroll", response_model=ApiResponse[EnrollResult])
def enroll(
    course_id: int,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=enroll_course(db, current_user, course_id))


@router.delete("/courses/{course_id}/enrollment", response_model=ApiResponse[dict])
def drop(
    course_id: int,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=drop_course(db, current_user, course_id))
