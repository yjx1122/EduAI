from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy import case, func, or_
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppError
from app.models.assessment import Assignment, Grade, Submission
from app.models.course import Category, Chapter, Course, Enrollment
from app.models.learning import LearningProgress
from app.models.user import User
from app.schemas.course import (
    ChapterDetail,
    CourseCardOut,
    CourseDetailOut,
    CourseListData,
    EnrollResult,
)
from app.services.progress_service import (
    course_progress,
    course_progress_map,
    course_study_seconds,
    has_started,
)
from app.utils.labels import difficulty_label

SORT_OPTIONS = ("comprehensive", "popular", "latest")


def _enrollment_map(db: Session, student_id: int) -> dict:
    rows = db.query(Enrollment).filter(Enrollment.student_id == student_id).all()
    return {row.course_id: row for row in rows}


def _student_count_map(db: Session, course_ids: List[int]) -> dict:
    if not course_ids:
        return {}
    return dict(
        db.query(Enrollment.course_id, func.count(Enrollment.id))
        .filter(Enrollment.course_id.in_(course_ids), Enrollment.status != "dropped")
        .group_by(Enrollment.course_id)
        .all()
    )


def _chapter_count_map(db: Session, course_ids: List[int]) -> dict:
    if not course_ids:
        return {}
    return dict(
        db.query(Chapter.course_id, func.count(Chapter.id))
        .filter(Chapter.course_id.in_(course_ids))
        .group_by(Chapter.course_id)
        .all()
    )


def _learning_status(enrollment: Optional[Enrollment], progress: dict, started: bool, course_status: str) -> str:
    if enrollment is None or enrollment.status == "dropped":
        return "archived" if course_status == "archived" else "available"
    if progress.get("is_completed"):
        return "completed"
    if started or progress.get("completed", 0) > 0:
        return "in_progress"
    return "not_started"


def _enroll_error(course: Course) -> Optional[str]:
    if course.status == "draft":
        return "课程尚未发布，暂不能选课"
    if course.status == "archived":
        return "课程已归档，不接受新的选课"
    return None


def list_courses(
    db: Session,
    user: User,
    page: int,
    page_size: int,
    keyword: Optional[str],
    category_id: Optional[int],
    difficulty: Optional[str] = None,
    sort: str = "comprehensive",
) -> CourseListData:
    query = db.query(Course).options(joinedload(Course.category), joinedload(Course.teacher))

    if user.role == "student":
        query = query.filter(Course.status.in_(("published", "archived")))
    elif user.role == "teacher":
        query = query.filter(or_(Course.status == "published", Course.teacher_id == user.id))

    if keyword and keyword.strip():
        like = "%{}%".format(keyword.strip())
        query = query.filter(
            or_(Course.title.ilike(like), Course.subtitle.ilike(like), Course.description.ilike(like))
        )
    if category_id:
        query = query.filter(Course.category_id == category_id)
    if difficulty in ("beginner", "intermediate", "advanced"):
        query = query.filter(Course.difficulty == difficulty)

    total = query.with_entities(func.count(Course.id)).scalar() or 0

    if sort == "popular":
        popularity = func.count(Enrollment.id).filter(Enrollment.status != "dropped")
        query = query.outerjoin(Enrollment, Enrollment.course_id == Course.id).group_by(Course.id)
        query = query.order_by(popularity.desc(), Course.id.desc())
    elif sort == "latest":
        query = query.order_by(Course.created_at.desc(), Course.id.desc())
    else:
        # 综合排序：已发布优先，其次选课人数，再按更新时间
        popularity = func.count(Enrollment.id).filter(Enrollment.status != "dropped")
        query = query.outerjoin(Enrollment, Enrollment.course_id == Course.id).group_by(Course.id)
        query = query.order_by(
            case((Course.status == "published", 0), else_=1),
            popularity.desc(),
            Course.updated_at.desc(),
        )

    courses = query.offset((page - 1) * page_size).limit(page_size).all()
    course_ids = [c.id for c in courses]

    enrollments = _enrollment_map(db, user.id) if user.role == "student" else {}
    student_counts = _student_count_map(db, course_ids)
    chapter_counts = _chapter_count_map(db, course_ids)
    progress_map = course_progress_map(db, user.id, course_ids) if user.role == "student" else {}

    items = []
    for course in courses:
        enrollment = enrollments.get(course.id)
        enrolled = enrollment is not None and enrollment.status != "dropped"
        progress = progress_map.get(course.id, {"percent": 0, "is_completed": False})
        started = (
            has_started(db, user.id, course.id) if user.role == "student" and enrolled else False
        )
        items.append(
            CourseCardOut(
                id=course.id,
                title=course.title,
                subtitle=course.subtitle,
                cover=course.cover,
                difficulty=course.difficulty,
                difficulty_label=difficulty_label(course.difficulty),
                estimated_hours=course.estimated_hours,
                category_id=course.category_id,
                category_name=course.category.name if course.category else "",
                teacher_name=course.teacher.real_name if course.teacher else "",
                status=course.status,
                chapter_count=int(chapter_counts.get(course.id, 0)),
                student_count=int(student_counts.get(course.id, 0)),
                is_enrolled=enrolled,
                enrollment_status=enrollment.status if enrollment else None,
                learning_status=_learning_status(enrollment, progress, started, course.status),
                progress_percent=progress["percent"] if enrolled else 0,
            )
        )
    return CourseListData(items=items, total=total, page=page, page_size=page_size)


def _latest_chapter(db: Session, student_id: int, course_id: int) -> Optional[int]:
    row = (
        db.query(LearningProgress.chapter_id)
        .join(Chapter, LearningProgress.chapter_id == Chapter.id)
        .filter(LearningProgress.student_id == student_id, Chapter.course_id == course_id)
        .order_by(LearningProgress.last_studied_at.desc())
        .first()
    )
    return row[0] if row else None


def get_course_detail(db: Session, user: User, course_id: int) -> CourseDetailOut:
    course = (
        db.query(Course)
        .options(
            joinedload(Course.category),
            joinedload(Course.teacher),
            joinedload(Course.chapters),
        )
        .filter(Course.id == course_id)
        .first()
    )
    if course is None:
        raise AppError("课程不存在", 404)

    if user.role == "student" and course.status == "draft":
        raise AppError("课程不存在或尚未发布", 404)
    if user.role == "teacher" and course.status == "draft" and course.teacher_id != user.id:
        raise AppError("无权查看该课程", 403)

    enrollment = None
    progress = {"total": len(course.chapters), "completed": 0, "percent": 0, "is_completed": False}
    if user.role == "student":
        enrollment = (
            db.query(Enrollment)
            .filter(Enrollment.student_id == user.id, Enrollment.course_id == course_id)
            .first()
        )
        progress = course_progress(db, user.id, course_id)

    is_enrolled = enrollment is not None and enrollment.status != "dropped"
    can_read_content = user.role in ("teacher", "admin") or is_enrolled
    can_enroll = (
        user.role == "student"
        and not is_enrolled
        and _enroll_error(course) is None
        and len(course.chapters) > 0
    )

    chapters: List[ChapterDetail] = []
    for ch in sorted(course.chapters, key=lambda x: (x.sort_order, x.id)):
        chapters.append(
            ChapterDetail(
                id=ch.id,
                title=ch.title,
                sort_order=ch.sort_order,
                estimated_minutes=ch.estimated_minutes,
                content=ch.content if can_read_content else None,
            )
        )

    student_count = (
        db.query(func.count(Enrollment.id))
        .filter(Enrollment.course_id == course_id, Enrollment.status != "dropped")
        .scalar()
        or 0
    )

    return CourseDetailOut(
        id=course.id,
        title=course.title,
        subtitle=course.subtitle,
        description=course.description,
        cover=course.cover,
        difficulty=course.difficulty,
        difficulty_label=difficulty_label(course.difficulty),
        estimated_hours=course.estimated_hours,
        status=course.status,
        category_id=course.category_id,
        category_name=course.category.name if course.category else "",
        teacher_name=course.teacher.real_name if course.teacher else "",
        is_enrolled=is_enrolled,
        enrollment_status=enrollment.status if enrollment else None,
        can_enroll=can_enroll,
        can_learn=can_read_content and user.role == "student",
        chapter_count=len(chapters),
        student_count=int(student_count),
        completed_chapter_count=progress["completed"],
        progress_percent=progress["percent"],
        last_chapter_id=_latest_chapter(db, user.id, course_id) if is_enrolled else None,
        chapters=chapters,
    )


def enroll_course(db: Session, student: User, course_id: int) -> EnrollResult:
    course = db.query(Course).filter(Course.id == course_id).with_for_update().first()
    if course is None:
        raise AppError("课程不存在", 404)
    reason = _enroll_error(course)
    if reason:
        raise AppError(reason, 409)
    chapter_count = db.query(func.count(Chapter.id)).filter(Chapter.course_id == course_id).scalar() or 0
    if chapter_count == 0:
        raise AppError("课程暂无章节内容，暂不能选课", 409)

    enrollment = (
        db.query(Enrollment)
        .filter(Enrollment.student_id == student.id, Enrollment.course_id == course_id)
        .with_for_update()
        .first()
    )
    progress = course_progress(db, student.id, course_id)

    if enrollment is None:
        enrollment = Enrollment(
            student_id=student.id,
            course_id=course_id,
            enrolled_at=datetime.now(),
            status="completed" if progress["is_completed"] else "active",
        )
        db.add(enrollment)
        db.flush()
        message = "选课成功"
    elif enrollment.status == "dropped":
        # 重新选课：恢复原选课关系，保留历史学习进度。
        enrollment.status = "completed" if progress["is_completed"] else "active"
        message = "已重新选课，历史学习进度已保留"
    else:
        message = "你已经选过这门课程"

    next_chapter = (
        db.query(Chapter)
        .filter(Chapter.course_id == course_id)
        .order_by(Chapter.sort_order.asc(), Chapter.id.asc())
        .first()
    )
    db.commit()
    db.refresh(enrollment)
    return EnrollResult(
        course_id=course_id,
        enrollment_id=enrollment.id,
        status=enrollment.status,
        message=message,
        progress_percent=progress["percent"],
        next_chapter_id=next_chapter.id if next_chapter else None,
    )


def drop_course(db: Session, student: User, course_id: int) -> dict:
    enrollment = (
        db.query(Enrollment)
        .filter(Enrollment.student_id == student.id, Enrollment.course_id == course_id)
        .with_for_update()
        .first()
    )
    if enrollment is None or enrollment.status == "dropped":
        raise AppError("你尚未选修该课程", 404)

    submission_count = (
        db.query(func.count(Submission.id))
        .join(Assignment, Submission.assignment_id == Assignment.id)
        .filter(Submission.student_id == student.id, Assignment.course_id == course_id)
        .scalar()
        or 0
    )
    grade_exists = (
        db.query(Grade.id)
        .filter(Grade.student_id == student.id, Grade.course_id == course_id)
        .first()
        is not None
    )
    if submission_count or grade_exists:
        raise AppError(
            "该课程已有作业提交或正式成绩记录，为避免影响成绩归档，暂不支持退课",
            409,
        )

    # 软状态变更：不删除选课记录与学习历史。
    enrollment.status = "dropped"
    db.commit()
    return {"course_id": course_id, "status": "dropped", "history_kept": True}


def list_categories(db: Session) -> List[Category]:
    return db.query(Category).order_by(Category.sort_order.asc(), Category.id.asc()).all()
