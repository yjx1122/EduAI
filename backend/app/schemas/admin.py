from typing import Dict, List, Optional

from pydantic import BaseModel, EmailStr, Field


# ---------- 用户管理 ----------
class AdminUserItem(BaseModel):
    id: int
    username: str
    real_name: str
    email: Optional[str] = None
    avatar: Optional[str] = None
    role: str
    role_label: str
    status: str
    status_label: str
    last_login_at: Optional[str] = None
    created_at: str


class AdminUserListData(BaseModel):
    items: List[AdminUserItem]
    total: int
    page: int
    page_size: int
    role_counts: Dict[str, int] = {}


class UserCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_\-\.]+$")
    password: str = Field(..., min_length=8, max_length=128)
    real_name: str = Field(..., min_length=1, max_length=64)
    role: str = "student"
    email: Optional[EmailStr] = None
    avatar: Optional[str] = None


class UserUpdateRequest(BaseModel):
    real_name: Optional[str] = Field(None, min_length=1, max_length=64)
    email: Optional[EmailStr] = None
    avatar: Optional[str] = None
    # 显式提供时会被拒绝，保证角色只能通过受控流程修改。
    role: Optional[str] = None


class UserStatusRequest(BaseModel):
    status: str


class PasswordResetRequest(BaseModel):
    new_password: str = Field(..., min_length=8, max_length=128)


# ---------- 课程管理 ----------
class AdminCourseItem(BaseModel):
    id: int
    title: str
    cover: Optional[str] = None
    category_name: str
    teacher_name: str
    status: str
    status_label: str
    chapter_count: int
    student_count: int
    updated_at: str


class AdminCourseListData(BaseModel):
    items: List[AdminCourseItem]
    total: int
    page: int
    page_size: int
    status_counts: Dict[str, int] = {}


# ---------- 分类管理 ----------
class AdminCategoryItem(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    icon: Optional[str] = None
    sort_order: int
    course_count: int = 0


class CategoryCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    description: Optional[str] = Field(None, max_length=255)
    icon: Optional[str] = Field(None, max_length=64)
    sort_order: int = 0


class CategoryUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=64)
    description: Optional[str] = Field(None, max_length=255)
    icon: Optional[str] = Field(None, max_length=64)
    sort_order: Optional[int] = None
