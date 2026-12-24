from datetime import datetime, timedelta
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.models.assessment import Assignment, Grade, Submission
from app.models.course import Chapter, Course, Enrollment
from app.models.learning import LearningLog, LearningProgress
from app.models.user import User
from app.schemas.course import MyCourseDetailItem, MyCoursesData, MyCoursesSummary
from app.schemas.dashboard import (
    ContinueLearningItem,
    DashboardUser,
    FeaturedCourseItem,
    MyCourseItem,
    PendingAssignmentItem,
    StudentDashboardData,
    StudentSummary,
    WeeklyActivityPoint,
)
from app.services.progress_service import (
    course_progress_map,
    course_study_seconds,
    derive_status,
    format_datetime,
    ordered_chapters,
    progress_by_chapter,
    total_study_seconds,
)
from app.utils.labels import difficulty_label, greeting_by_hour

WEEKDAY_LABELS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
# 只有这些行为携带“有效学习时长”，浏览课程等行为不计入时长统计。
STUDY_ACTIONS = ("study", "complete_chapter")


def _weekly_activity(db: Session, student_id: int) -> List[WeeklyActivityPoint]:
    today = datetime.now().date()
    start = today - timedelta(days=6)
    rows = (
        db.query(func.date(LearningLog.created_at), func.sum(LearningLog.duration_seconds))
        .filter(
            LearningLog.student_id == student_id,
            LearningLog.action_type.in_(STUDY_ACTIONS),
            LearningLog.created_at >= datetime.combine(start, datetime.min.time()),
        )
        .group_by(func.date(LearningLog.created_at))
        .all()
    )
    by_date: Dict[str, int] = {}
    for day, seconds in rows:
        key = str(day)[:10]
        by_date[key] = by_date.get(key, 0) + int(seconds or 0)

    points = []
    for offset in range(7):
        day = start + timedelta(days=offset)
        key = day.isoformat()
        seconds = by_date.get(key, 0)
        points.append(
            WeeklyActivityPoint(
                date=key,
                label=WEEKDAY_LABELS[day.weekday()],
                minutes=int(round(seconds / 60)),
            )
        )
    return points


def _next_chapter(db: Session, student_id: int, course_id: int) -> Optional[Chapter]:
    chapters = ordered_chapters(db, course_id)
    progress_map = progress_by_chapter(db, student_id, [c.id for c in chapters])
    for chapter in chapters:
        row = progress_map.get(chapter.id)
        if row is None or not row.is_completed:
            return chapter
    return None


def get_my_courses(db: Session, user: User) -> MyCoursesData:
    enrollments = (
        db.query(Enrollment)
        .options(
            joinedload(Enrollment.course).joinedload(Course.category),
            joinedload(Enrollment.course).joinedload(Course.teacher),
        )
        .filter(Enrollment.student_id == user.id)
        .all()
    )
    course_ids = [e.course_id for e in enrollments if e.course is not None]
    progress_map = course_progress_map(db, user.id, course_ids)

    last_studied_map = dict(
        db.query(Chapter.course_id, func.max(LearningProgress.last_studied_at))
        .join(LearningProgress, LearningProgress.chapter_id == Chapter.id)
        .filter(LearningProgress.student_id == user.id)
        .group_by(Chapter.course_id)
        .all()
    )

    items: List[MyCourseDetailItem] = []
    history = 0
    learning = 0
    completed = 0
    total_seconds = 0
    for enrollment in enrollments:
        course = enrollment.course
        if course is None:
            continue
        info = progress_map.get(course.id, {"total": 0, "completed": 0, "percent": 0, "is_completed": False})
        seconds = course_study_seconds(db, user.id, course.id)
        total_seconds += seconds
        last_studied = last_studied_map.get(course.id)
        started = info["completed"] > 0 or last_studied is not None
        status = derive_status(enrollment, info, has_activity=started)

        if enrollment.status == "dropped":
            history += 1
        elif status == "completed":
            completed += 1
        else:
            learning += 1

        next_chapter = _next_chapter(db, user.id, course.id) if enrollment.status != "dropped" else None

        can_drop = True
        drop_reason = None
        if enrollment.status == "dropped":
            can_drop = False
            drop_reason = "已退课"
        else:
            has_submission = (
                db.query(Submission.id)
                .join(Assignment, Submission.assignment_id == Assignment.id)
                .filter(Submission.student_id == user.id, Assignment.course_id == course.id)
                .first()
            )
            has_grade = (
                db.query(Grade.id).filter(Grade.student_id == user.id, Grade.course_id == course.id).first()
            )
            if has_submission or has_grade:
                can_drop = False
                drop_reason = "已有作业提交或成绩记录，暂不支持退课"

        items.append(
            MyCourseDetailItem(
                course_id=course.id,
                title=course.title,
                cover=course.cover,
                category_name=course.category.name if course.category else "",
                teacher_name=course.teacher.real_name if course.teacher else "",
                difficulty_label=difficulty_label(course.difficulty),
                estimated_hours=course.estimated_hours,
                course_status=course.status,
                enrollment_status=enrollment.status,
                learning_status=status,
                completed_chapters=info["completed"],
                total_chapters=info["total"],
                progress_percent=info["percent"],
                study_hours=round(seconds / 3600, 1),
                last_studied_at=format_datetime(last_studied),
                next_chapter_id=next_chapter.id if next_chapter else None,
                next_chapter_title=next_chapter.title if next_chapter else None,
                can_drop=can_drop,
                drop_block_reason=drop_reason,
            )
        )

    items.sort(key=lambda item: item.last_studied_at or "", reverse=True)
    return MyCoursesData(
        summary=MyCoursesSummary(
            total=len(items),
            learning=learning,
            completed=completed,
            history=history,
            total_study_hours=round(total_seconds / 3600, 1),
        ),
        items=items,
    )


def get_student_dashboard(db: Session, user: User) -> StudentDashboardData:
    now = datetime.now()
    enrollments = (
        db.query(Enrollment)
        .options(
            joinedload(Enrollment.course).joinedload(Course.category),
            joinedload(Enrollment.course).joinedload(Course.teacher),
        )
        .filter(Enrollment.student_id == user.id, Enrollment.status != "dropped")
        .all()
    )
    course_ids = [e.course_id for e in enrollments if e.course is not None]
    progress_map = course_progress_map(db, user.id, course_ids)

    total_seconds = total_study_seconds(db, user.id)

    completed_course_count = 0
    active_course_count = 0
    my_courses: List[MyCourseItem] = []
    for enrollment in enrollments:
        course = enrollment.course
        if course is None:
            continue
        info = progress_map.get(course.id, {"percent": 0, "is_completed": False})
        started = info["completed"] > 0 or enrollment.status == "completed"
        status = derive_status(enrollment, info, has_activity=started)
        if status == "completed":
            completed_course_count += 1
        else:
            active_course_count += 1
        my_courses.append(
            MyCourseItem(
                course_id=course.id,
                title=course.title,
                cover=course.cover,
                category_name=course.category.name if course.category else "",
                teacher_name=course.teacher.real_name if course.teacher else "",
                progress_percent=info["percent"],
                status=status,
            )
        )
    my_courses.sort(key=lambda item: (item.status == "completed", -item.progress_percent))

    latest_progress = (
        db.query(LearningProgress, Chapter, Course)
        .join(Chapter, LearningProgress.chapter_id == Chapter.id)
        .join(Course, Chapter.course_id == Course.id)
        .join(
            Enrollment,
            (Enrollment.course_id == Course.id) & (Enrollment.student_id == LearningProgress.student_id),
        )
        .filter(
            LearningProgress.student_id == user.id,
            LearningProgress.last_studied_at.isnot(None),
            Enrollment.status != "dropped",
        )
        .order_by(LearningProgress.last_studied_at.desc())
        .all()
    )
    continue_learning: List[ContinueLearningItem] = []
    seen_courses = set()
    for progress, _chapter, course in latest_progress:
        if course.id in seen_courses:
            continue
        info = progress_map.get(course.id)
        if info is None or info["percent"] >= 100:
            continue
        next_chapter = _next_chapter(db, user.id, course.id)
        continue_learning.append(
            ContinueLearningItem(
                course_id=course.id,
                course_title=course.title,
                cover=course.cover,
                progress_percent=info["percent"],
                next_chapter_id=next_chapter.id if next_chapter else None,
                next_chapter_title=next_chapter.title if next_chapter else None,
                last_studied_at=progress.last_studied_at.isoformat() if progress.last_studied_at else None,
            )
        )
        seen_courses.add(course.id)
        if len(continue_learning) >= 2:
            break

    submitted_ids = {
        row[0] for row in db.query(Submission.assignment_id).filter(Submission.student_id == user.id).all()
    }
    assignment_rows = (
        db.query(Assignment, Course)
        .join(Course, Assignment.course_id == Course.id)
        .filter(
            Assignment.course_id.in_(course_ids) if course_ids else False,
            Assignment.status == "published",
        )
        .order_by(Assignment.deadline.asc())
        .all()
    )
    pending_assignments: List[PendingAssignmentItem] = []
    upcoming_pending = 0
    for assignment, course in assignment_rows:
        if assignment.id in submitted_ids:
            continue
        if assignment.deadline >= now:
            upcoming_pending += 1
        days_left = (assignment.deadline.date() - now.date()).days
        pending_assignments.append(
            PendingAssignmentItem(
                id=assignment.id,
                title=assignment.title,
                course_id=course.id,
                course_title=course.title,
                deadline=assignment.deadline.strftime("%Y-%m-%d %H:%M"),
                days_left=days_left,
                is_overdue=assignment.deadline < now,
            )
        )
    pending_assignments.sort(key=lambda item: (item.is_overdue, item.deadline))

    enrolled_set = set(course_ids)
    popular_rows = (
        db.query(Course, func.count(Enrollment.id).label("cnt"))
        .outerjoin(
            Enrollment,
            (Enrollment.course_id == Course.id) & (Enrollment.status != "dropped"),
        )
        .options(joinedload(Course.category), joinedload(Course.teacher))
        .filter(Course.status == "published")
        .group_by(Course.id)
        .order_by(func.count(Enrollment.id).desc(), Course.id.asc())
        .limit(12)
        .all()
    )
    featured: List[FeaturedCourseItem] = []
    for course, _count in popular_rows:
        if course.id in enrolled_set:
            continue
        featured.append(
            FeaturedCourseItem(
                id=course.id,
                title=course.title,
                cover=course.cover,
                category_name=course.category.name if course.category else "",
                teacher_name=course.teacher.real_name if course.teacher else "",
                estimated_hours=course.estimated_hours,
                difficulty=course.difficulty,
                difficulty_label=difficulty_label(course.difficulty),
            )
        )
        if len(featured) >= 6:
            break

    return StudentDashboardData(
        user=DashboardUser(
            id=user.id,
            real_name=user.real_name,
            avatar=user.avatar,
            username=user.username,
            role=user.role,
        ),
        greeting="%s，%s" % (greeting_by_hour(now), user.real_name),
        summary=StudentSummary(
            active_course_count=active_course_count,
            completed_course_count=completed_course_count,
            total_study_hours=round(total_seconds / 3600, 1),
            pending_assignment_count=upcoming_pending,
        ),
        weekly_activity=_weekly_activity(db, user.id),
        continue_learning=continue_learning,
        my_courses=my_courses,
        pending_assignments=pending_assignments[:6],
        featured_courses=featured,
    )
