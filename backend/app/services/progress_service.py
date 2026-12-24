"""统一的课程进度与学习时长计算。

课程完成率 = 已完成章节数 / 课程总章节数 × 100%，无章节时为 0%。
所有页面（学生首页、我的课程、课程详情、在线学习、教师学情）都复用这里，
避免各页面口径不一致。

累计有效学习时长只使用 learning_progress.study_seconds 作为唯一来源，
不与 learning_logs 的时长相加。
"""

from datetime import datetime
from typing import Dict, Iterable, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.course import Chapter, Enrollment
from app.models.learning import LearningProgress

STATUS_LABELS = {
    "not_started": "未开始",
    "in_progress": "学习中",
    "completed": "已完成",
    "dropped": "已退课",
}


def course_progress_map(db: Session, student_id: int, course_ids: Iterable[int]) -> Dict[int, Dict]:
    course_ids = list(course_ids)
    if not course_ids:
        return {}
    totals = dict(
        db.query(Chapter.course_id, func.count(Chapter.id))
        .filter(Chapter.course_id.in_(course_ids))
        .group_by(Chapter.course_id)
        .all()
    )
    completed = dict(
        db.query(Chapter.course_id, func.count(LearningProgress.id))
        .join(LearningProgress, LearningProgress.chapter_id == Chapter.id)
        .filter(
            Chapter.course_id.in_(course_ids),
            LearningProgress.student_id == student_id,
            LearningProgress.is_completed.is_(True),
        )
        .group_by(Chapter.course_id)
        .all()
    )
    result: Dict[int, Dict] = {}
    for course_id in course_ids:
        total = int(totals.get(course_id, 0))
        done = int(completed.get(course_id, 0))
        result[course_id] = {
            "total": total,
            "completed": done,
            "percent": round(done / total * 100) if total else 0,
            "is_completed": total > 0 and done >= total,
        }
    return result


def course_progress(db: Session, student_id: int, course_id: int) -> Dict:
    return course_progress_map(db, student_id, [course_id]).get(
        course_id, {"total": 0, "completed": 0, "percent": 0, "is_completed": False}
    )


def total_study_seconds(db: Session, student_id: int) -> int:
    return int(
        db.query(func.coalesce(func.sum(LearningProgress.study_seconds), 0))
        .filter(LearningProgress.student_id == student_id)
        .scalar()
        or 0
    )


def course_study_seconds(db: Session, student_id: int, course_id: int) -> int:
    return int(
        db.query(func.coalesce(func.sum(LearningProgress.study_seconds), 0))
        .join(Chapter, LearningProgress.chapter_id == Chapter.id)
        .filter(LearningProgress.student_id == student_id, Chapter.course_id == course_id)
        .scalar()
        or 0
    )


def ordered_chapters(db: Session, course_id: int) -> List[Chapter]:
    return (
        db.query(Chapter)
        .filter(Chapter.course_id == course_id)
        .order_by(Chapter.sort_order.asc(), Chapter.id.asc())
        .all()
    )


def progress_by_chapter(db: Session, student_id: int, chapter_ids: Iterable[int]) -> Dict[int, LearningProgress]:
    chapter_ids = list(chapter_ids)
    if not chapter_ids:
        return {}
    rows = (
        db.query(LearningProgress)
        .filter(
            LearningProgress.student_id == student_id,
            LearningProgress.chapter_id.in_(chapter_ids),
        )
        .all()
    )
    return {row.chapter_id: row for row in rows}


def derive_status(
    enrollment: Optional[Enrollment], progress: Dict, has_activity: bool = False
) -> str:
    """根据真实数据推导学习状态，避免依赖手动维护的状态字段。"""
    if enrollment is not None and enrollment.status == "dropped":
        return "dropped"
    if progress.get("total", 0) > 0 and progress.get("completed", 0) >= progress["total"]:
        return "completed"
    if progress.get("completed", 0) > 0 or has_activity:
        return "in_progress"
    return "not_started"


def completed_chapter_ids(db: Session, student_id: int, course_ids: Iterable[int]) -> set:
    """学生在一组课程中已完成章节的 ID 集合（供学习计划等复用）。"""
    course_ids = list(course_ids)
    if not course_ids:
        return set()
    rows = (
        db.query(LearningProgress.chapter_id)
        .join(Chapter, LearningProgress.chapter_id == Chapter.id)
        .filter(
            LearningProgress.student_id == student_id,
            LearningProgress.is_completed.is_(True),
            Chapter.course_id.in_(course_ids),
        )
        .all()
    )
    return {row[0] for row in rows}


def has_started(db: Session, student_id: int, course_id: int) -> bool:
    exists = (
        db.query(LearningProgress.id)
        .join(Chapter, LearningProgress.chapter_id == Chapter.id)
        .filter(LearningProgress.student_id == student_id, Chapter.course_id == course_id)
        .first()
    )
    return exists is not None


def sync_enrollment_status(db: Session, enrollment: Enrollment, progress: Dict) -> Enrollment:
    """课程全部章节完成后，把选课状态同步为 completed（不覆盖 dropped）。"""
    if enrollment.status == "dropped":
        return enrollment
    desired = "completed" if progress.get("is_completed") else "active"
    if enrollment.status != desired:
        enrollment.status = desired
    return enrollment


def format_datetime(value: Optional[datetime]) -> Optional[str]:
    return value.strftime("%Y-%m-%d %H:%M") if value else None
