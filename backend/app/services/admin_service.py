"""管理员业务：用户管理、课程管理、分类管理。

安全约束（后端强制执行）：
- 只有管理员可访问这些接口。
- 不能禁用/降级自己，也不能禁用最后一个启用状态的管理员。
- 普通用户接口不能修改角色为管理员，也不会返回密码信息。
- 密码重置会递增 token_version，使旧 JWT 立即失效。
- 不提供物理删除用户；被引用的分类也不能删除。
"""

from datetime import datetime
from typing import Dict, List, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppError
from app.core.security import hash_password
from app.models.course import Category, Chapter, Course, Enrollment
from app.models.user import User
from app.schemas.admin import (
    AdminCategoryItem,
    AdminCourseItem,
    AdminCourseListData,
    AdminUserItem,
    AdminUserListData,
)
from app.schemas.dashboard import AdminDashboardData

VALID_ROLES = ("student", "teacher", "admin")
STATUS_LABELS = {"active": "正常", "disabled": "已禁用"}
ROLE_LABELS = {"student": "学生", "teacher": "教师", "admin": "管理员"}
COURSE_STATUS_LABELS = {"draft": "草稿", "published": "已发布", "archived": "已归档"}


# ---------------------------------------------------------------- 系统总览
def get_admin_dashboard(db: Session) -> AdminDashboardData:
    from app.core.config import settings
    from app.models.assessment import Assignment
    from app.models.learning import LearningLog
    from app.schemas.dashboard import (
        AdminDashboardData,
        AdminStats,
        CategoryDistributionItem,
        RecentUserItem,
        RoleDistributionItem,
    )
    from app.utils.labels import ROLE_LABELS as DASH_ROLE_LABELS

    user_total = int(db.query(func.count(User.id)).scalar() or 0)
    role_counts = dict(db.query(User.role, func.count(User.id)).group_by(User.role).all())
    course_total = int(db.query(func.count(Course.id)).scalar() or 0)
    published_course_count = int(
        db.query(func.count(Course.id)).filter(Course.status == "published").scalar() or 0
    )
    category_rows = (
        db.query(Category.name, func.count(Course.id))
        .outerjoin(Course, Course.category_id == Category.id)
        .group_by(Category.id)
        .order_by(Category.sort_order.asc())
        .all()
    )
    recent_users = db.query(User).order_by(User.created_at.desc(), User.id.desc()).limit(6).all()

    return AdminDashboardData(
        stats=AdminStats(
            user_total=user_total,
            student_count=int(role_counts.get("student", 0)),
            teacher_count=int(role_counts.get("teacher", 0)),
            admin_count=int(role_counts.get("admin", 0)),
            course_total=course_total,
            published_course_count=published_course_count,
            enrollment_count=int(db.query(func.count(Enrollment.id)).scalar() or 0),
            assignment_count=int(db.query(func.count(Assignment.id)).scalar() or 0),
            learning_log_count=int(db.query(func.count(LearningLog.id)).scalar() or 0),
        ),
        role_distribution=[
            RoleDistributionItem(role=role, label=DASH_ROLE_LABELS.get(role, role), count=count)
            for role, count in sorted(role_counts.items())
        ],
        category_distribution=[
            CategoryDistributionItem(name=name, count=int(count)) for name, count in category_rows
        ],
        recent_users=[
            RecentUserItem(
                id=u.id,
                username=u.username,
                real_name=u.real_name,
                role=u.role,
                status=u.status,
                created_at=u.created_at.strftime("%Y-%m-%d %H:%M"),
            )
            for u in recent_users
        ],
        system_status={
            "api": "running",
            "database": "connected",
            "database_type": "sqlite" if settings.is_sqlite else "mysql",
            "ncf_model": "not_loaded",
            "mlp_model": "not_loaded",
            "version": settings.APP_VERSION,
        },
    )


# ---------------------------------------------------------------- 用户管理
def list_users(
    db: Session,
    page: int = 1,
    page_size: int = 10,
    keyword: Optional[str] = None,
    role: Optional[str] = None,
    status: Optional[str] = None,
) -> AdminUserListData:
    query = db.query(User)
    if keyword and keyword.strip():
        like = "%{}%".format(keyword.strip())
        query = query.filter(or_(User.username.ilike(like), User.real_name.ilike(like)))
    if role in VALID_ROLES:
        query = query.filter(User.role == role)
    if status in ("active", "disabled"):
        query = query.filter(User.status == status)

    total = query.with_entities(func.count(User.id)).scalar() or 0
    users = query.order_by(User.created_at.desc(), User.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    role_counts = dict(db.query(User.role, func.count(User.id)).group_by(User.role).all())
    return AdminUserListData(
        items=[_user_item(u) for u in users],
        total=total,
        page=page,
        page_size=page_size,
        role_counts={k: int(v) for k, v in role_counts.items()},
    )


def _user_item(user: User) -> AdminUserItem:
    return AdminUserItem(
        id=user.id,
        username=user.username,
        real_name=user.real_name,
        email=user.email,
        avatar=user.avatar,
        role=user.role,
        role_label=ROLE_LABELS.get(user.role, user.role),
        status=user.status,
        status_label=STATUS_LABELS.get(user.status, user.status),
        last_login_at=user.last_login_at.strftime("%Y-%m-%d %H:%M") if user.last_login_at else None,
        created_at=user.created_at.strftime("%Y-%m-%d %H:%M"),
    )


def create_user(db: Session, payload) -> AdminUserItem:
    if payload.role not in ("student", "teacher"):
        raise AppError("只能创建学生或教师账号", 422)
    if db.query(User.id).filter(User.username == payload.username.strip()).first():
        raise AppError("用户名已存在", 409)
    if payload.email and db.query(User.id).filter(User.email == payload.email).first():
        raise AppError("邮箱已被使用", 409)
    user = User(
        username=payload.username.strip(),
        password_hash=hash_password(payload.password),
        real_name=payload.real_name.strip(),
        email=payload.email,
        avatar=payload.avatar or "/assets/avatars/student.svg",
        role=payload.role,
        status="active",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _user_item(user)


def update_user(db: Session, target_id: int, payload, current: User) -> AdminUserItem:
    user = db.get(User, target_id)
    if user is None:
        raise AppError("用户不存在", 404)
    data = payload.model_dump(exclude_unset=True)
    if "role" in data and data["role"] is not None:
        raise AppError("不允许通过编辑接口修改用户角色", 403)
    if user.id == current.id and data.get("status") == "disabled":
        raise AppError("不能禁用当前正在使用的账号", 409)
    if "email" in data and data["email"]:
        exists = db.query(User.id).filter(User.email == data["email"], User.id != user.id).first()
        if exists:
            raise AppError("邮箱已被使用", 409)
    for field in ("real_name", "email", "avatar"):
        if field in data and data[field] is not None:
            setattr(user, field, data[field])
    db.commit()
    db.refresh(user)
    return _user_item(user)


def update_user_status(db: Session, target_id: int, status: str, current: User) -> AdminUserItem:
    if status not in ("active", "disabled"):
        raise AppError("账号状态不合法", 422)
    user = db.get(User, target_id)
    if user is None:
        raise AppError("用户不存在", 404)
    if status == "disabled":
        if user.id == current.id:
            raise AppError("不能禁用当前正在使用的账号", 409)
        if user.role == "admin":
            active_admins = (
                db.query(func.count(User.id))
                .filter(User.role == "admin", User.status == "active")
                .scalar()
                or 0
            )
            if active_admins <= 1:
                raise AppError("系统必须保留至少一个启用状态的管理员", 409)
    user.status = status
    db.commit()
    db.refresh(user)
    return _user_item(user)


def reset_password(db: Session, target_id: int, new_password: str) -> AdminUserItem:
    user = db.get(User, target_id)
    if user is None:
        raise AppError("用户不存在", 404)
    user.password_hash = hash_password(new_password)
    # 递增版本号，使旧 JWT 立即失效。
    user.token_version = int(user.token_version or 0) + 1
    db.commit()
    db.refresh(user)
    return _user_item(user)


# ---------------------------------------------------------------- 课程管理
def list_courses(
    db: Session,
    page: int = 1,
    page_size: int = 10,
    keyword: Optional[str] = None,
    status: Optional[str] = None,
    category_id: Optional[int] = None,
    teacher_id: Optional[int] = None,
) -> AdminCourseListData:
    query = db.query(Course).options(joinedload(Course.category), joinedload(Course.teacher))
    if keyword and keyword.strip():
        like = "%{}%".format(keyword.strip())
        query = query.filter(or_(Course.title.ilike(like), Course.subtitle.ilike(like)))
    if status in ("draft", "published", "archived"):
        query = query.filter(Course.status == status)
    if category_id:
        query = query.filter(Course.category_id == category_id)
    if teacher_id:
        query = query.filter(Course.teacher_id == teacher_id)

    total = query.with_entities(func.count(Course.id)).scalar() or 0
    courses = query.order_by(Course.updated_at.desc(), Course.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    course_ids = [c.id for c in courses]
    chapter_counts = dict(
        db.query(Chapter.course_id, func.count(Chapter.id))
        .filter(Chapter.course_id.in_(course_ids) if course_ids else False)
        .group_by(Chapter.course_id)
        .all()
    )
    enrollment_counts = dict(
        db.query(Enrollment.course_id, func.count(Enrollment.id))
        .filter(Enrollment.course_id.in_(course_ids) if course_ids else False, Enrollment.status != "dropped")
        .group_by(Enrollment.course_id)
        .all()
    )
    status_counts = dict(db.query(Course.status, func.count(Course.id)).group_by(Course.status).all())
    return AdminCourseListData(
        items=[
            AdminCourseItem(
                id=c.id,
                title=c.title,
                cover=c.cover,
                category_name=c.category.name if c.category else "",
                teacher_name=c.teacher.real_name if c.teacher else "",
                status=c.status,
                status_label=COURSE_STATUS_LABELS.get(c.status, c.status),
                chapter_count=int(chapter_counts.get(c.id, 0)),
                student_count=int(enrollment_counts.get(c.id, 0)),
                updated_at=c.updated_at.strftime("%Y-%m-%d %H:%M"),
            )
            for c in courses
        ],
        total=total,
        page=page,
        page_size=page_size,
        status_counts={k: int(v) for k, v in status_counts.items()},
    )


# ---------------------------------------------------------------- 分类管理
def list_categories(db: Session) -> List[AdminCategoryItem]:
    counts = dict(
        db.query(Course.category_id, func.count(Course.id)).group_by(Course.category_id).all()
    )
    categories = db.query(Category).order_by(Category.sort_order.asc(), Category.id.asc()).all()
    return [
        AdminCategoryItem(
            id=c.id,
            name=c.name,
            description=c.description,
            icon=c.icon,
            sort_order=c.sort_order,
            course_count=int(counts.get(c.id, 0)),
        )
        for c in categories
    ]


def create_category(db: Session, payload) -> AdminCategoryItem:
    if db.query(Category.id).filter(Category.name == payload.name.strip()).first():
        raise AppError("分类名称已存在", 409)
    category = Category(
        name=payload.name.strip(),
        description=payload.description,
        icon=payload.icon or "book",
        sort_order=payload.sort_order,
        created_at=datetime.now(),
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return AdminCategoryItem(
        id=category.id,
        name=category.name,
        description=category.description,
        icon=category.icon,
        sort_order=category.sort_order,
        course_count=0,
    )


def update_category(db: Session, category_id: int, payload) -> AdminCategoryItem:
    category = db.get(Category, category_id)
    if category is None:
        raise AppError("分类不存在", 404)
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"]:
        exists = (
            db.query(Category.id)
            .filter(Category.name == data["name"].strip(), Category.id != category_id)
            .first()
        )
        if exists:
            raise AppError("分类名称已存在", 409)
        category.name = data["name"].strip()
    for field in ("description", "icon", "sort_order"):
        if field in data and data[field] is not None:
            setattr(category, field, data[field])
    db.commit()
    db.refresh(category)
    count = db.query(func.count(Course.id)).filter(Course.category_id == category_id).scalar() or 0
    return AdminCategoryItem(
        id=category.id,
        name=category.name,
        description=category.description,
        icon=category.icon,
        sort_order=category.sort_order,
        course_count=int(count),
    )


def delete_category(db: Session, category_id: int) -> None:
    category = db.get(Category, category_id)
    if category is None:
        raise AppError("分类不存在", 404)
    count = db.query(func.count(Course.id)).filter(Course.category_id == category_id).scalar() or 0
    if count:
        raise AppError("该分类下仍有 %d 门课程，不能删除" % count, 409)
    db.delete(category)
    db.commit()
