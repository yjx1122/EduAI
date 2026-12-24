"""教师课程与章节管理。

权限规则（后端强制执行）：
- 教师只能管理本人课程与章节；管理员拥有全平台权限。
- 存在选课、学习、作业或成绩记录的课程不能物理删除，只能归档。
- 已被学生学习过的章节不能删除。
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppError
from app.models.assessment import Assignment, Grade, Submission
from app.models.course import Category, Chapter, Course, Enrollment
from app.models.learning import LearningLog, LearningProgress
from app.models.user import User
from app.schemas.dashboard import (
    DashboardUser,
    RecentSubmissionItem,
    TeacherCourseItem,
    TeacherDashboardData,
)
from app.schemas.teacher import (
    ChapterEditorItem,
    StudentProgressItem,
    TeacherCourseCard,
    TeacherCourseListData,
)
from app.services.progress_service import (
    STATUS_LABELS,
    course_progress_map,
    course_study_seconds,
    derive_status,
    format_datetime,
    has_started,
)
from app.utils.labels import difficulty_label, greeting_by_hour

COURSE_STATUS_LABELS = {"draft": "草稿", "published": "已发布", "archived": "已归档"}
VALID_COVERS = [
    "/assets/covers/python.svg",
    "/assets/covers/algorithms.svg",
    "/assets/covers/os.svg",
    "/assets/covers/database.svg",
    "/assets/covers/software-engineering.svg",
    "/assets/covers/network.svg",
    "/assets/covers/deep-learning.svg",
    "/assets/covers/machine-learning.svg",
    "/assets/covers/vue.svg",
    "/assets/covers/java.svg",
    "/assets/covers/data-viz.svg",
    "/assets/covers/linux.svg",
]


# ---------------------------------------------------------------- 教师工作台
def get_teacher_dashboard(db: Session, user: User) -> TeacherDashboardData:
    courses = (
        db.query(Course)
        .options(joinedload(Course.category))
        .filter(Course.teacher_id == user.id)
        .order_by(Course.created_at.desc())
        .all()
    )
    course_ids = [c.id for c in courses]

    student_count = 0
    if course_ids:
        student_count = int(
            db.query(func.count(func.distinct(Enrollment.student_id)))
            .filter(
                Enrollment.course_id.in_(course_ids),
                Enrollment.status != "dropped",
            )
            .scalar()
            or 0
        )

    chapter_counts = _chapter_counts(db, course_ids)
    enrollment_counts = _student_counts(db, course_ids)

    pending_grading = 0
    graded = 0
    if course_ids:
        pending_grading = int(
            db.query(func.count(Submission.id))
            .join(Assignment, Submission.assignment_id == Assignment.id)
            .filter(
                Assignment.course_id.in_(course_ids),
                Submission.status.in_(("submitted", "late")),
            )
            .scalar()
            or 0
        )
        graded = int(
            db.query(func.count(Submission.id))
            .join(Assignment, Submission.assignment_id == Assignment.id)
            .filter(Assignment.course_id.in_(course_ids), Submission.status == "graded")
            .scalar()
            or 0
        )

    recent_rows = (
        db.query(Submission, Assignment, Course, User)
        .join(Assignment, Submission.assignment_id == Assignment.id)
        .join(Course, Assignment.course_id == Course.id)
        .join(User, Submission.student_id == User.id)
        .filter(Course.teacher_id == user.id)
        .order_by(Submission.submitted_at.desc())
        .limit(6)
        .all()
    )
    recent_submissions: List[RecentSubmissionItem] = [
        RecentSubmissionItem(
            id=submission.id,
            student_name=student.real_name,
            assignment_title=assignment.title,
            course_title=course.title,
            submitted_at=submission.submitted_at.strftime("%Y-%m-%d %H:%M"),
            status=submission.status,
            score=submission.score,
        )
        for submission, assignment, course, student in recent_rows
    ]

    return TeacherDashboardData(
        user=DashboardUser(
            id=user.id,
            real_name=user.real_name,
            avatar=user.avatar,
            username=user.username,
            role=user.role,
        ),
        greeting="%s，%s" % (greeting_by_hour(datetime.now()), user.real_name),
        course_count=len(courses),
        student_count=student_count,
        pending_grading_count=pending_grading,
        graded_count=graded,
        courses=[
            TeacherCourseItem(
                id=course.id,
                title=course.title,
                cover=course.cover,
                category_name=course.category.name if course.category else "",
                difficulty=course.difficulty,
                status=course.status,
                chapter_count=int(chapter_counts.get(course.id, 0)),
                student_count=int(enrollment_counts.get(course.id, 0)),
            )
            for course in courses
        ],
        recent_submissions=recent_submissions,
    )


# ---------------------------------------------------------------- 权限辅助
def get_manageable_course(db: Session, user: User, course_id: int) -> Course:
    course = db.query(Course).filter(Course.id == course_id).first()
    if course is None:
        raise AppError("课程不存在", 404)
    if user.role != "admin" and course.teacher_id != user.id:
        raise AppError("无权管理其他教师的课程", 403)
    return course


def _get_chapter(db: Session, user: User, chapter_id: int) -> Chapter:
    chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
    if chapter is None:
        raise AppError("章节不存在", 404)
    get_manageable_course(db, user, chapter.course_id)
    return chapter


# ---------------------------------------------------------------- 课程列表
def _student_counts(db: Session, course_ids: List[int]) -> Dict[int, int]:
    if not course_ids:
        return {}
    return dict(
        db.query(Enrollment.course_id, func.count(Enrollment.id))
        .filter(Enrollment.course_id.in_(course_ids), Enrollment.status != "dropped")
        .group_by(Enrollment.course_id)
        .all()
    )


def _chapter_counts(db: Session, course_ids: List[int]) -> Dict[int, int]:
    if not course_ids:
        return {}
    return dict(
        db.query(Chapter.course_id, func.count(Chapter.id))
        .filter(Chapter.course_id.in_(course_ids))
        .group_by(Chapter.course_id)
        .all()
    )


def list_teacher_courses(
    db: Session,
    user: User,
    page: int,
    page_size: int,
    keyword: Optional[str] = None,
    status: Optional[str] = None,
    category_id: Optional[int] = None,
) -> TeacherCourseListData:
    query = db.query(Course).options(joinedload(Course.category), joinedload(Course.teacher))
    if user.role != "admin":
        query = query.filter(Course.teacher_id == user.id)
    if keyword and keyword.strip():
        like = "%{}%".format(keyword.strip())
        query = query.filter(or_(Course.title.ilike(like), Course.subtitle.ilike(like)))
    if status in ("draft", "published", "archived"):
        query = query.filter(Course.status == status)
    if category_id:
        query = query.filter(Course.category_id == category_id)

    total = query.with_entities(func.count(Course.id)).scalar() or 0
    courses = (
        query.order_by(Course.updated_at.desc(), Course.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    course_ids = [c.id for c in courses]
    students = _student_counts(db, course_ids)
    chapters = _chapter_counts(db, course_ids)

    status_counts = dict(
        db.query(Course.status, func.count(Course.id))
        .filter(Course.teacher_id == user.id if user.role != "admin" else True)
        .group_by(Course.status)
        .all()
    )

    items = [
        TeacherCourseCard(
            id=c.id,
            title=c.title,
            subtitle=c.subtitle,
            cover=c.cover,
            category_id=c.category_id,
            category_name=c.category.name if c.category else "",
            teacher_name=c.teacher.real_name if c.teacher else "",
            difficulty=c.difficulty,
            difficulty_label=difficulty_label(c.difficulty),
            status=c.status,
            status_label=COURSE_STATUS_LABELS.get(c.status, c.status),
            chapter_count=int(chapters.get(c.id, 0)),
            student_count=int(students.get(c.id, 0)),
            estimated_hours=c.estimated_hours,
            updated_at=c.updated_at.strftime("%Y-%m-%d %H:%M"),
        )
        for c in courses
    ]
    return TeacherCourseListData(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        draft_count=int(status_counts.get("draft", 0)),
        published_count=int(status_counts.get("published", 0)),
        archived_count=int(status_counts.get("archived", 0)),
    )


# ---------------------------------------------------------------- 课程 CRUD
def _validate_category(db: Session, category_id: int) -> Category:
    category = db.query(Category).filter(Category.id == category_id).first()
    if category is None:
        raise AppError("课程分类不存在", 422)
    return category


def create_course(db: Session, user: User, payload) -> Course:
    if user.role not in ("teacher", "admin"):
        raise AppError("只有教师或管理员可以创建课程", 403)
    _validate_category(db, payload.category_id)
    if payload.cover and payload.cover not in VALID_COVERS:
        raise AppError("课程封面不在可选范围内", 422)

    course = Course(
        category_id=payload.category_id,
        teacher_id=user.id,
        title=payload.title.strip(),
        subtitle=(payload.subtitle or "").strip() or None,
        description=(payload.description or "").strip() or None,
        cover=payload.cover,
        difficulty=payload.difficulty,
        estimated_hours=payload.estimated_hours,
        status="draft",
    )
    db.add(course)
    db.commit()
    db.refresh(course)
    return course


def update_course(db: Session, user: User, course_id: int, payload) -> Course:
    course = get_manageable_course(db, user, course_id)
    data = payload.model_dump(exclude_unset=True)
    if "category_id" in data and data["category_id"] is not None:
        _validate_category(db, data["category_id"])
    if data.get("cover") and data["cover"] not in VALID_COVERS:
        raise AppError("课程封面不在可选范围内", 422)
    for field in ("title", "subtitle", "description", "cover", "difficulty", "estimated_hours", "category_id"):
        if field in data:
            setattr(course, field, data[field])
    course.updated_at = datetime.now()
    db.commit()
    db.refresh(course)
    return course


def _publish_check(db: Session, course: Course) -> List[str]:
    problems = []
    if not course.title or not course.title.strip():
        problems.append("课程名称不能为空")
    if not course.category_id:
        problems.append("必须选择课程分类")
    if not course.teacher_id:
        problems.append("课程必须指定授课教师")
    if not course.description or not course.description.strip():
        problems.append("课程简介不能为空")
    chapters = db.query(Chapter).filter(Chapter.course_id == course.id).all()
    if not chapters:
        problems.append("至少需要一个章节")
    elif not any((ch.content or "").strip() for ch in chapters):
        problems.append("至少需要一个具有实际教学内容的章节")
    return problems


def publish_course(db: Session, user: User, course_id: int) -> Course:
    course = get_manageable_course(db, user, course_id)
    if course.status == "published":
        return course
    problems = _publish_check(db, course)
    if problems:
        raise AppError("课程尚不满足发布条件：" + "；".join(problems), 409)
    course.status = "published"
    course.updated_at = datetime.now()
    db.commit()
    db.refresh(course)
    return course


def archive_course(db: Session, user: User, course_id: int) -> Course:
    course = get_manageable_course(db, user, course_id)
    if course.status == "archived":
        return course
    course.status = "archived"
    course.updated_at = datetime.now()
    db.commit()
    db.refresh(course)
    return course


def delete_course(db: Session, user: User, course_id: int) -> None:
    course = get_manageable_course(db, user, course_id)
    enrollment_count = db.query(func.count(Enrollment.id)).filter(Enrollment.course_id == course_id).scalar()
    log_count = db.query(func.count(LearningLog.id)).filter(LearningLog.course_id == course_id).scalar()
    progress_count = (
        db.query(func.count(LearningProgress.id))
        .join(Chapter, LearningProgress.chapter_id == Chapter.id)
        .filter(Chapter.course_id == course_id)
        .scalar()
    )
    assignment_count = db.query(func.count(Assignment.id)).filter(Assignment.course_id == course_id).scalar()
    grade_count = db.query(func.count(Grade.id)).filter(Grade.course_id == course_id).scalar()
    if enrollment_count or log_count or progress_count or assignment_count or grade_count:
        raise AppError("课程已存在选课或学习记录，不能删除，请改为归档", 409)
    db.delete(course)
    db.commit()


# ---------------------------------------------------------------- 章节管理
def list_chapters(db: Session, user: User, course_id: int) -> List[ChapterEditorItem]:
    get_manageable_course(db, user, course_id)
    chapters = (
        db.query(Chapter)
        .filter(Chapter.course_id == course_id)
        .order_by(Chapter.sort_order.asc(), Chapter.id.asc())
        .all()
    )
    learned_ids = {
        row[0]
        for row in db.query(LearningProgress.chapter_id)
        .filter(LearningProgress.chapter_id.in_([c.id for c in chapters]) if chapters else False)
        .all()
    }
    return [
        ChapterEditorItem(
            id=ch.id,
            title=ch.title,
            sort_order=ch.sort_order,
            estimated_minutes=ch.estimated_minutes,
            content=ch.content or "",
            has_learning_records=ch.id in learned_ids,
            updated_at=ch.updated_at.strftime("%Y-%m-%d %H:%M"),
        )
        for ch in chapters
    ]


def create_chapter(db: Session, user: User, course_id: int, payload) -> Chapter:
    get_manageable_course(db, user, course_id)
    max_order = db.query(func.max(Chapter.sort_order)).filter(Chapter.course_id == course_id).scalar() or 0
    chapter = Chapter(
        course_id=course_id,
        title=payload.title.strip(),
        content=payload.content or "",
        estimated_minutes=payload.estimated_minutes,
        sort_order=int(max_order) + 1,
    )
    db.add(chapter)
    db.commit()
    db.refresh(chapter)
    return chapter


def update_chapter(db: Session, user: User, chapter_id: int, payload) -> Chapter:
    chapter = _get_chapter(db, user, chapter_id)
    data = payload.model_dump(exclude_unset=True)
    for field in ("title", "content", "estimated_minutes"):
        if field in data and data[field] is not None:
            setattr(chapter, field, data[field])
    chapter.updated_at = datetime.now()
    db.commit()
    db.refresh(chapter)
    return chapter


def delete_chapter(db: Session, user: User, chapter_id: int) -> None:
    chapter = _get_chapter(db, user, chapter_id)
    learned = db.query(LearningProgress.id).filter(LearningProgress.chapter_id == chapter_id).first()
    logged = db.query(LearningLog.id).filter(LearningLog.chapter_id == chapter_id).first()
    if learned or logged:
        raise AppError("该章节已有学生学习记录，不能删除", 409)
    course_id = chapter.course_id
    db.delete(chapter)
    db.flush()
    # 重新压缩排序，避免联合唯一约束出现空洞冲突。
    remaining = (
        db.query(Chapter)
        .filter(Chapter.course_id == course_id)
        .order_by(Chapter.sort_order.asc(), Chapter.id.asc())
        .all()
    )
    _reorder(db, remaining)
    db.commit()


def _reorder(db: Session, chapters: List[Chapter]) -> None:
    # 先移到负数临时区，避免 (course_id, sort_order) 唯一约束在交换时冲突。
    for index, chapter in enumerate(chapters):
        chapter.sort_order = -(index + 1)
    db.flush()
    for index, chapter in enumerate(chapters):
        chapter.sort_order = index + 1
    db.flush()


def reorder_chapters(db: Session, user: User, course_id: int, chapter_ids: List[int]) -> List[Chapter]:
    get_manageable_course(db, user, course_id)
    chapters = db.query(Chapter).filter(Chapter.course_id == course_id).all()
    existing_ids = {ch.id for ch in chapters}
    submitted = set(chapter_ids)
    if len(submitted) != len(chapter_ids):
        raise AppError("章节 ID 不能重复", 422)
    if submitted != existing_ids:
        raise AppError("提交的章节列表必须完整覆盖当前课程的所有章节", 422)

    by_id = {ch.id: ch for ch in chapters}
    ordered = [by_id[cid] for cid in chapter_ids]
    _reorder(db, ordered)
    db.commit()
    return ordered


# ---------------------------------------------------------------- 学生学习情况
def course_students(
    db: Session,
    user: User,
    course_id: int,
    keyword: Optional[str] = None,
    status: Optional[str] = None,
    sort: str = "progress",
) -> List[StudentProgressItem]:
    course = get_manageable_course(db, user, course_id)
    enrollments = (
        db.query(Enrollment)
        .options(joinedload(Enrollment.student))
        .filter(Enrollment.course_id == course_id, Enrollment.status != "dropped")
        .all()
    )
    student_ids = [e.student_id for e in enrollments]

    total_chapters = db.query(func.count(Chapter.id)).filter(Chapter.course_id == course_id).scalar() or 0
    completed_map = dict(
        db.query(LearningProgress.student_id, func.count(LearningProgress.id))
        .join(Chapter, LearningProgress.chapter_id == Chapter.id)
        .filter(
            Chapter.course_id == course_id,
            LearningProgress.student_id.in_(student_ids) if student_ids else False,
            LearningProgress.is_completed.is_(True),
        )
        .group_by(LearningProgress.student_id)
        .all()
    )
    seconds_map = dict(
        db.query(LearningProgress.student_id, func.sum(LearningProgress.study_seconds))
        .join(Chapter, LearningProgress.chapter_id == Chapter.id)
        .filter(
            Chapter.course_id == course_id,
            LearningProgress.student_id.in_(student_ids) if student_ids else False,
        )
        .group_by(LearningProgress.student_id)
        .all()
    )
    last_map = dict(
        db.query(LearningProgress.student_id, func.max(LearningProgress.last_studied_at))
        .join(Chapter, LearningProgress.chapter_id == Chapter.id)
        .filter(
            Chapter.course_id == course_id,
            LearningProgress.student_id.in_(student_ids) if student_ids else False,
        )
        .group_by(LearningProgress.student_id)
        .all()
    )
    completed_chapters_map: Dict[int, List[str]] = {}
    completed_rows = (
        db.query(LearningProgress.student_id, Chapter.title)
        .join(Chapter, LearningProgress.chapter_id == Chapter.id)
        .filter(
            Chapter.course_id == course_id,
            LearningProgress.is_completed.is_(True),
        )
        .order_by(Chapter.sort_order.asc())
        .all()
    )
    for student_id, title in completed_rows:
        completed_chapters_map.setdefault(student_id, []).append(title)

    now = datetime.now()
    seven_days_ago = now - timedelta(days=7)
    items: List[StudentProgressItem] = []
    for enrollment in enrollments:
        student = enrollment.student
        if student is None:
            continue
        completed = int(completed_map.get(student.id, 0))
        percent = round(completed / total_chapters * 100) if total_chapters else 0
        last_studied = last_map.get(student.id)
        if completed >= total_chapters and total_chapters > 0:
            learning_status = "completed"
        elif completed > 0 or last_studied:
            learning_status = "in_progress"
        else:
            learning_status = "not_started"

        reminder = None
        if learning_status == "not_started":
            reminder = "尚未开始学习"
        elif last_studied and last_studied < seven_days_ago:
            reminder = "最近 7 天没有学习记录"
        elif total_chapters and percent < 30:
            reminder = "课程完成率较低"

        if keyword and keyword.strip() and keyword.strip() not in student.real_name and keyword.strip() not in student.username:
            continue
        if status and status != learning_status:
            continue

        items.append(
            StudentProgressItem(
                student_id=student.id,
                real_name=student.real_name,
                username=student.username,
                avatar=student.avatar,
                enrolled_at=enrollment.enrolled_at.strftime("%Y-%m-%d %H:%M"),
                completed_chapters=completed,
                total_chapters=int(total_chapters),
                progress_percent=percent,
                study_hours=round(int(seconds_map.get(student.id, 0) or 0) / 3600, 1),
                last_studied_at=format_datetime(last_studied),
                learning_status=learning_status,
                learning_status_label=STATUS_LABELS.get(learning_status, learning_status),
                completed_chapter_titles=completed_chapters_map.get(student.id, []),
                reminder=reminder,
            )
        )

    if sort == "study":
        items.sort(key=lambda item: item.study_hours, reverse=True)
    elif sort == "recent":
        items.sort(key=lambda item: item.last_studied_at or "", reverse=True)
    else:
        items.sort(key=lambda item: item.progress_percent, reverse=True)
    return items


__all__ = [
    "COURSE_STATUS_LABELS",
    "VALID_COVERS",
    "archive_course",
    "course_students",
    "create_chapter",
    "create_course",
    "delete_chapter",
    "delete_course",
    "get_manageable_course",
    "list_chapters",
    "list_teacher_courses",
    "publish_course",
    "reorder_chapters",
    "update_chapter",
    "update_course",
]
