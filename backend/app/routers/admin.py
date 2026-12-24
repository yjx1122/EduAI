from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_admin
from app.models.user import User
from app.schemas.admin import (
    AdminCategoryItem,
    AdminCourseListData,
    AdminUserItem,
    AdminUserListData,
    CategoryCreateRequest,
    CategoryUpdateRequest,
    PasswordResetRequest,
    UserCreateRequest,
    UserStatusRequest,
    UserUpdateRequest,
)
from app.schemas.common import ApiResponse
from app.schemas.dashboard import AdminDashboardData
from app.services import admin_service as svc
from app.services import teacher_service as teacher_svc

router = APIRouter(prefix="/admin", tags=["管理员端"])


@router.get("/dashboard", response_model=ApiResponse[AdminDashboardData])
def admin_dashboard(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=svc.get_admin_dashboard(db))


# ---------------- 用户 ----------------
@router.get("/users", response_model=ApiResponse[AdminUserListData])
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
    keyword: Optional[str] = Query(None, max_length=64),
    role: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=svc.list_users(db, page, page_size, keyword, role, status))


@router.post("/users", response_model=ApiResponse[AdminUserItem])
def create_user(
    payload: UserCreateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=svc.create_user(db, payload))


@router.patch("/users/{user_id}", response_model=ApiResponse[AdminUserItem])
def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=svc.update_user(db, user_id, payload, current_user))


@router.patch("/users/{user_id}/status", response_model=ApiResponse[AdminUserItem])
def update_user_status(
    user_id: int,
    payload: UserStatusRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=svc.update_user_status(db, user_id, payload.status, current_user))


@router.post("/users/{user_id}/reset-password", response_model=ApiResponse[AdminUserItem])
def reset_password(
    user_id: int,
    payload: PasswordResetRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=svc.reset_password(db, user_id, payload.new_password))


# ---------------- 课程 ----------------
@router.get("/courses", response_model=ApiResponse[AdminCourseListData])
def list_courses(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=50),
    keyword: Optional[str] = Query(None, max_length=64),
    status: Optional[str] = Query(None),
    category_id: Optional[int] = Query(None, ge=1),
    teacher_id: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return ApiResponse(
        data=svc.list_courses(db, page, page_size, keyword, status, category_id, teacher_id)
    )


@router.post("/courses/{course_id}/archive", response_model=ApiResponse[dict])
def archive_course(
    course_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    course = teacher_svc.archive_course(db, current_user, course_id)
    return ApiResponse(data={"course_id": course.id, "status": course.status})


@router.post("/courses/{course_id}/publish", response_model=ApiResponse[dict])
def publish_course(
    course_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    course = teacher_svc.publish_course(db, current_user, course_id)
    return ApiResponse(data={"course_id": course.id, "status": course.status})


# ---------------- 分类 ----------------
@router.get("/categories", response_model=ApiResponse[List[AdminCategoryItem]])
def list_categories(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=svc.list_categories(db))


@router.post("/categories", response_model=ApiResponse[AdminCategoryItem])
def create_category(
    payload: CategoryCreateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=svc.create_category(db, payload))


@router.patch("/categories/{category_id}", response_model=ApiResponse[AdminCategoryItem])
def update_category(
    category_id: int,
    payload: CategoryUpdateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=svc.update_category(db, category_id, payload))


@router.delete("/categories/{category_id}", response_model=ApiResponse[dict])
def delete_category(
    category_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    svc.delete_category(db, category_id)
    return ApiResponse(data={"category_id": category_id, "deleted": True})
