from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_teacher
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.dashboard import TeacherDashboardData
from app.schemas.teacher import (
    ChapterCreateRequest,
    ChapterEditorItem,
    ChapterOrderRequest,
    ChapterUpdateRequest,
    CourseCreateRequest,
    CourseManageResult,
    CourseUpdateRequest,
    StudentProgressItem,
    TeacherCourseListData,
)
from app.services import teacher_service as svc

router = APIRouter(prefix="/teacher", tags=["教师端"])


@router.get("/dashboard", response_model=ApiResponse[TeacherDashboardData])
def teacher_dashboard(
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=svc.get_teacher_dashboard(db, current_user))


# ---------------- 课程 ----------------
@router.get("/courses", response_model=ApiResponse[TeacherCourseListData])
def teacher_courses(
    page: int = Query(1, ge=1),
    page_size: int = Query(8, ge=1, le=24),
    keyword: Optional[str] = Query(None, max_length=64),
    status: Optional[str] = Query(None),
    category_id: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(
        data=svc.list_teacher_courses(db, current_user, page, page_size, keyword, status, category_id)
    )


@router.post("/courses", response_model=ApiResponse[CourseManageResult])
def create_course(
    payload: CourseCreateRequest,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    course = svc.create_course(db, current_user, payload)
    return ApiResponse(
        data=CourseManageResult(id=course.id, title=course.title, status=course.status, status_label="草稿", message="课程已创建")
    )


@router.patch("/courses/{course_id}", response_model=ApiResponse[CourseManageResult])
def update_course(
    course_id: int,
    payload: CourseUpdateRequest,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    course = svc.update_course(db, current_user, course_id, payload)
    return ApiResponse(
        data=CourseManageResult(
            id=course.id, title=course.title, status=course.status, status_label="已保存", message="课程信息已更新"
        )
    )


@router.post("/courses/{course_id}/publish", response_model=ApiResponse[CourseManageResult])
def publish_course(
    course_id: int,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    course = svc.publish_course(db, current_user, course_id)
    return ApiResponse(
        data=CourseManageResult(id=course.id, title=course.title, status=course.status, status_label="已发布", message="课程已发布")
    )


@router.post("/courses/{course_id}/archive", response_model=ApiResponse[CourseManageResult])
def archive_course(
    course_id: int,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    course = svc.archive_course(db, current_user, course_id)
    return ApiResponse(
        data=CourseManageResult(id=course.id, title=course.title, status=course.status, status_label="已归档", message="课程已归档")
    )


@router.delete("/courses/{course_id}", response_model=ApiResponse[dict])
def delete_course(
    course_id: int,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    svc.delete_course(db, current_user, course_id)
    return ApiResponse(data={"course_id": course_id, "deleted": True})


@router.get("/courses/{course_id}/students", response_model=ApiResponse[List[StudentProgressItem]])
def course_students(
    course_id: int,
    keyword: Optional[str] = Query(None, max_length=64),
    status: Optional[str] = Query(None),
    sort: str = Query("progress"),
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=svc.course_students(db, current_user, course_id, keyword, status, sort))


# ---------------- 章节 ----------------
@router.get("/courses/{course_id}/chapters", response_model=ApiResponse[List[ChapterEditorItem]])
def list_chapters(
    course_id: int,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=svc.list_chapters(db, current_user, course_id))


@router.post("/courses/{course_id}/chapters", response_model=ApiResponse[ChapterEditorItem])
def create_chapter(
    course_id: int,
    payload: ChapterCreateRequest,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    chapter = svc.create_chapter(db, current_user, course_id, payload)
    return ApiResponse(
        data=ChapterEditorItem(
            id=chapter.id,
            title=chapter.title,
            sort_order=chapter.sort_order,
            estimated_minutes=chapter.estimated_minutes,
            content=chapter.content or "",
            has_learning_records=False,
            updated_at=chapter.updated_at.strftime("%Y-%m-%d %H:%M"),
        )
    )


@router.patch("/chapters/{chapter_id}", response_model=ApiResponse[ChapterEditorItem])
def update_chapter(
    chapter_id: int,
    payload: ChapterUpdateRequest,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    chapter = svc.update_chapter(db, current_user, chapter_id, payload)
    from app.models.learning import LearningProgress

    has_records = (
        db.query(LearningProgress.id).filter(LearningProgress.chapter_id == chapter.id).first() is not None
    )
    return ApiResponse(
        data=ChapterEditorItem(
            id=chapter.id,
            title=chapter.title,
            sort_order=chapter.sort_order,
            estimated_minutes=chapter.estimated_minutes,
            content=chapter.content or "",
            has_learning_records=has_records,
            updated_at=chapter.updated_at.strftime("%Y-%m-%d %H:%M"),
        )
    )


@router.delete("/chapters/{chapter_id}", response_model=ApiResponse[dict])
def delete_chapter(
    chapter_id: int,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    svc.delete_chapter(db, current_user, chapter_id)
    return ApiResponse(data={"chapter_id": chapter_id, "deleted": True})


@router.put("/courses/{course_id}/chapters/order", response_model=ApiResponse[dict])
def reorder_chapters(
    course_id: int,
    payload: ChapterOrderRequest,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    ordered = svc.reorder_chapters(db, current_user, course_id, payload.chapter_ids)
    return ApiResponse(data={"course_id": course_id, "order": [c.id for c in ordered]})
