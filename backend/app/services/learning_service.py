"""在线学习业务：章节正文、章节完成、学习事件上报。

一致性要点：
- 学习事件、章节进度、最近学习时间在同一事务内更新，任何一步失败整体回滚。
- event_id 有唯一索引，重复上报返回稳定结果，不会重复累计。
- 同一学生的时间段重叠会被拒绝（只接受未重叠部分）。
- SQLite 下写操作通过进程内锁串行化，唯一索引作为数据库层兜底。
"""

import re
import threading
import uuid
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.course import Chapter, Course, Enrollment
from app.models.learning import LearningLog, LearningProgress
from app.models.user import User
from app.schemas.course import (
    ChapterContentOut,
    ChapterDetail,
    CompleteResult,
    LearningChapterItem,
    LearningCourseInfo,
    LearningEventRequest,
    LearningEventResult,
)
from app.services.progress_service import (
    course_progress,
    ordered_chapters,
    progress_by_chapter,
    sync_enrollment_status,
)

STUDY_ACTION = "study"
EVENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_\-]{8,64}$")
MAX_SINGLE_EVENT_SECONDS = 120  # 30 秒心跳的正常上限，留出重试合并余量
MAX_EVENT_BACKDATE = timedelta(hours=12)  # 允许网络中断后补报，但不接受过久离线时间
CLOCK_TOLERANCE = timedelta(minutes=5)

# uvicorn 在线程池中执行同步接口；进程内锁保证同一时刻只有一个写操作，
# 避免两个并发请求同时通过“无重叠”检查。多进程部署需要数据库级锁，
# 本项目为单机演示环境，唯一索引（event_id）仍可防止重复事件。
_write_lock = threading.Lock()


def _enrollment(db: Session, student_id: int, course_id: int) -> Enrollment:
    enrollment = (
        db.query(Enrollment)
        .filter(Enrollment.student_id == student_id, Enrollment.course_id == course_id)
        .first()
    )
    if enrollment is None or enrollment.status == "dropped":
        raise AppError("你尚未选修该课程", 403)
    return enrollment


def _chapter_of_course(db: Session, course_id: int, chapter_id: int) -> Chapter:
    chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
    if chapter is None:
        raise AppError("章节不存在", 404)
    if chapter.course_id != course_id:
        raise AppError("章节不属于该课程", 400)
    return chapter


def _student_total_seconds(db: Session, student_id: int) -> int:
    return int(
        db.query(func.coalesce(func.sum(LearningProgress.study_seconds), 0))
        .filter(LearningProgress.student_id == student_id)
        .scalar()
        or 0
    )


def _course_info(db: Session, course: Course, student_id: int) -> LearningCourseInfo:
    progress = course_progress(db, student_id, course.id)
    return LearningCourseInfo(
        id=course.id,
        title=course.title,
        teacher_name=course.teacher.real_name if course.teacher else "",
        category_name=course.category.name if course.category else "",
        status=course.status,
        chapter_count=progress["total"],
        completed_chapters=progress["completed"],
        progress_percent=progress["percent"],
        total_study_seconds=_student_total_seconds(db, student_id),
    )


def get_chapter_content(db: Session, student: User, course_id: int, chapter_id: int) -> ChapterContentOut:
    _enrollment(db, student.id, course_id)
    course = db.query(Course).filter(Course.id == course_id).first()
    if course is None:
        raise AppError("课程不存在", 404)
    chapter = _chapter_of_course(db, course_id, chapter_id)

    chapters = ordered_chapters(db, course_id)
    chapter_ids = [c.id for c in chapters]
    progress_map = progress_by_chapter(db, student.id, chapter_ids)

    items = []
    for ch in chapters:
        row = progress_map.get(ch.id)
        items.append(
            LearningChapterItem(
                id=ch.id,
                title=ch.title,
                sort_order=ch.sort_order,
                estimated_minutes=ch.estimated_minutes,
                is_completed=bool(row and row.is_completed),
                progress_percent=row.progress_percent if row else 0,
            )
        )

    index = chapter_ids.index(chapter.id)
    current = progress_map.get(chapter.id)
    info = _course_info(db, course, student.id)
    return ChapterContentOut(
        course=info,
        chapter=ChapterDetail(
            id=chapter.id,
            title=chapter.title,
            sort_order=chapter.sort_order,
            estimated_minutes=chapter.estimated_minutes,
            content=chapter.content,
        ),
        chapters=items,
        prev_chapter_id=chapter_ids[index - 1] if index > 0 else None,
        next_chapter_id=chapter_ids[index + 1] if index + 1 < len(chapter_ids) else None,
        is_completed=bool(current and current.is_completed),
        is_course_completed=info.progress_percent >= 100 and info.chapter_count > 0,
    )


def complete_chapter(db: Session, student: User, chapter_id: int) -> CompleteResult:
    chapter = db.query(Chapter).filter(Chapter.id == chapter_id).first()
    if chapter is None:
        raise AppError("章节不存在", 404)
    enrollment = _enrollment(db, student.id, chapter.course_id)
    course = db.query(Course).filter(Course.id == chapter.course_id).first()
    if course is None or course.status == "draft":
        raise AppError("课程当前不可学习", 409)

    with _write_lock:
        now = datetime.now()
        progress = (
            db.query(LearningProgress)
            .filter(LearningProgress.student_id == student.id, LearningProgress.chapter_id == chapter_id)
            .first()
        )
        already_completed = bool(progress and progress.is_completed)

        if progress is None:
            progress = LearningProgress(
                student_id=student.id,
                chapter_id=chapter_id,
                progress_percent=100,
                is_completed=True,
                study_seconds=0,
                completed_at=now,
                last_studied_at=now,
            )
            db.add(progress)
        elif not already_completed:
            # 已完成章节不修改首次完成时间，也不重复写完成日志。
            progress.progress_percent = 100
            progress.is_completed = True
            progress.completed_at = now
            progress.last_studied_at = now

        if not already_completed:
            db.add(
                LearningLog(
                    student_id=student.id,
                    course_id=chapter.course_id,
                    chapter_id=chapter.id,
                    action_type="complete_chapter",
                    duration_seconds=0,
                    created_at=now,
                    ended_at=now,
                )
            )
        db.flush()

        overall = course_progress(db, student.id, course.id)
        sync_enrollment_status(db, enrollment, overall)

        chapters = ordered_chapters(db, course.id)
        progress_map = progress_by_chapter(db, student.id, [c.id for c in chapters])
        next_chapter = None
        for ch in chapters:
            row = progress_map.get(ch.id)
            if row is None or not row.is_completed:
                next_chapter = ch
                break

        db.commit()

    return CompleteResult(
        chapter_id=chapter_id,
        already_completed=already_completed,
        completed_chapters=overall["completed"],
        chapter_count=overall["total"],
        progress_percent=overall["percent"],
        is_course_completed=overall["is_completed"],
        next_chapter_id=next_chapter.id if next_chapter else None,
        next_chapter_title=next_chapter.title if next_chapter else None,
    )


def _parse_time(value: Optional[str], field: str) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise AppError("%s 时间格式不正确" % field, 422)
    if parsed.tzinfo is not None:
        # 统一转换为服务器的本地时间
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def record_learning_event(db: Session, student: User, payload: LearningEventRequest) -> LearningEventResult:
    if not EVENT_ID_PATTERN.match(payload.event_id or ""):
        raise AppError("event_id 格式不正确（8-64 位字母、数字、下划线或连字符）", 422)
    if payload.duration_seconds <= 0:
        raise AppError("学习时长必须为正数", 422)
    if payload.duration_seconds > MAX_SINGLE_EVENT_SECONDS:
        raise AppError("单次学习时长异常（最大 %d 秒），请拆分后上报" % MAX_SINGLE_EVENT_SECONDS, 422)

    _enrollment(db, student.id, payload.course_id)
    _chapter_of_course(db, payload.course_id, payload.chapter_id)

    now = datetime.now()
    ended_at = _parse_time(payload.ended_at, "ended_at") or now
    started_at = _parse_time(payload.started_at, "started_at") or (
        ended_at - timedelta(seconds=payload.duration_seconds)
    )
    if started_at >= ended_at:
        raise AppError("学习时间段不合法：开始时间必须早于结束时间", 422)
    if ended_at > now + CLOCK_TOLERANCE:
        raise AppError("不能上报未来的学习时间", 422)
    if started_at < now - MAX_EVENT_BACKDATE:
        raise AppError("学习时间段过于久远，已无法计为有效学习", 422)
    duration = min(payload.duration_seconds, int((ended_at - started_at).total_seconds()))
    if duration <= 0:
        raise AppError("学习时间段不合法", 422)

    with _write_lock:
        existing = db.query(LearningLog).filter(LearningLog.event_id == payload.event_id).first()
        if existing is not None:
            same = (
                existing.student_id == student.id
                and existing.course_id == payload.course_id
                and existing.chapter_id == payload.chapter_id
            )
            db.rollback()
            if not same:
                raise AppError("event_id 已被其他学习内容使用", 409)
            progress = (
                db.query(LearningProgress)
                .filter(
                    LearningProgress.student_id == student.id,
                    LearningProgress.chapter_id == payload.chapter_id,
                )
                .first()
            )
            return LearningEventResult(
                event_id=payload.event_id,
                accepted_seconds=0,
                duplicate=True,
                chapter_study_seconds=progress.study_seconds if progress else 0,
                total_study_seconds=_student_total_seconds(db, student.id),
            )

        overlap_seconds = 0
        overlaps = (
            db.query(LearningLog)
            .filter(
                LearningLog.student_id == student.id,
                LearningLog.started_at.isnot(None),
                LearningLog.ended_at.isnot(None),
                LearningLog.started_at < ended_at,
                LearningLog.ended_at > started_at,
            )
            .all()
        )
        for log in overlaps:
            start = max(started_at, log.started_at)
            end = min(ended_at, log.ended_at)
            overlap_seconds += max(0, int((end - start).total_seconds()))
        accepted = duration - min(duration, overlap_seconds)
        if accepted <= 0:
            db.rollback()
            raise AppError("该时间段已有学习记录，不能重复计时", 409)

        log = LearningLog(
            student_id=student.id,
            course_id=payload.course_id,
            chapter_id=payload.chapter_id,
            action_type=STUDY_ACTION,
            duration_seconds=accepted,
            event_id=payload.event_id,
            started_at=started_at,
            ended_at=ended_at,
            created_at=ended_at,
        )
        db.add(log)

        progress = (
            db.query(LearningProgress)
            .filter(
                LearningProgress.student_id == student.id,
                LearningProgress.chapter_id == payload.chapter_id,
            )
            .first()
        )
        if progress is None:
            progress = LearningProgress(
                student_id=student.id,
                chapter_id=payload.chapter_id,
                progress_percent=0,
                is_completed=False,
                study_seconds=0,
                last_studied_at=ended_at,
            )
            db.add(progress)
            db.flush()
        # 原子自增，避免读-改-写丢失并发更新。
        db.execute(
            text(
                "UPDATE learning_progress SET study_seconds = study_seconds + :delta, "
                "last_studied_at = :now, updated_at = :now WHERE id = :pid"
            ),
            {"delta": accepted, "now": ended_at, "pid": progress.id},
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise AppError("学习事件重复提交，已被忽略", 409)

        db.expire_all()
        refreshed = (
            db.query(LearningProgress)
            .filter(
                LearningProgress.student_id == student.id,
                LearningProgress.chapter_id == payload.chapter_id,
            )
            .first()
        )
        chapter_seconds = refreshed.study_seconds if refreshed else 0
        total = _student_total_seconds(db, student.id)

    return LearningEventResult(
        event_id=payload.event_id,
        accepted_seconds=accepted,
        duplicate=False,
        chapter_study_seconds=chapter_seconds,
        total_study_seconds=total,
    )


def new_event_id() -> str:
    return uuid.uuid4().hex
