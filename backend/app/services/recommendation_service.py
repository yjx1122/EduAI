"""M3 智能课程推荐业务。

流程：JWT 学生 -> 最近 50 条学习行为 -> 已选课程 -> 已发布候选课程
-> 个性化条件判断 -> NeuMF 打分 -> 过滤已选/草稿/归档 -> 排序取 TopK -> 补充课程信息。

任何一步不满足个性化条件时都会降级为真实热门课程排序，并明确标记原因，
绝不返回随机结果或虚构课程。
"""

import logging
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppError
from app.models.course import Category, Chapter, Course, Enrollment
from app.models.learning import LearningLog, LearningProgress
from app.models.user import User
from ml.inference.recommender import (
    category_index_map,
    score_candidates,
    top_category_preference,
)

logger = logging.getLogger("eduai.recommendation")

MIN_BEHAVIOR_FOR_PERSONALIZED = 5
HISTORY_LIMIT = 50
MAX_TOP_K = 20


def _manager():
    from app.services.model_runtime import get_backend_model_manager

    return get_backend_model_manager()


def _recent_activity(db: Session, student_id: int) -> List[Dict]:
    """按学习时长聚合的近期行为（与离线特征口径一致：以分钟计的有效学习）。"""
    rows = (
        db.query(LearningLog)
        .filter(LearningLog.student_id == student_id)
        .order_by(LearningLog.created_at.desc(), LearningLog.id.desc())
        .limit(HISTORY_LIMIT)
        .all()
    )
    rows = list(reversed(rows))
    base = rows[0].created_at if rows else datetime.now()
    today = datetime.now().date()
    result = []
    for row in rows:
        anchor = row.ended_at or row.created_at or base
        # 用“相对今天的天数”作为时间轴，避免依赖学习时长推断起止时间。
        day = float((anchor.date() - today).days)
        result.append({
            "student_id": student_id, "course_id": row.course_id,
            "chapter_index": row.chapter_id or 0, "day": day,
            "minutes": max(0.0, float(row.duration_seconds or 0) / 60.0),
        })
    return result


def _course_category_map(db: Session) -> Dict[int, int]:
    return {row[0]: row[1] for row in db.query(Course.id, Course.category_id).all()}


def _enrolled_course_ids(db: Session, student_id: int) -> set:
    rows = db.query(Enrollment.course_id).filter(
        Enrollment.student_id == student_id, Enrollment.status != "dropped").all()
    return {row[0] for row in rows}


def _hot_courses(db: Session, exclude: set, top_k: int) -> List[Tuple[Course, float]]:
    """热门度 = 0.6 * 归一化选课人数 + 0.4 * 平均完成率（最大选课人数为 0 时定义 0.5 完成项）。"""
    courses = (
        db.query(Course)
        .options(joinedload(Course.category), joinedload(Course.teacher))
        .filter(Course.status == "published")
        .all()
    )
    courses = [c for c in courses if c.id not in exclude]
    if not courses:
        return []
    ids = [c.id for c in courses]
    enroll_counts = dict(
        db.query(Enrollment.course_id, func.count(Enrollment.id))
        .filter(Enrollment.course_id.in_(ids), Enrollment.status != "dropped")
        .group_by(Enrollment.course_id).all())
    max_enroll = max(enroll_counts.values()) if enroll_counts else 0

    chapter_counts = dict(
        db.query(Chapter.course_id, func.count(Chapter.id))
        .filter(Chapter.course_id.in_(ids)).group_by(Chapter.course_id).all())
    completed_counts = dict(
        db.query(Chapter.course_id, func.count(LearningProgress.id))
        .join(LearningProgress, LearningProgress.chapter_id == Chapter.id)
        .filter(Chapter.course_id.in_(ids), LearningProgress.is_completed.is_(True))
        .group_by(Chapter.course_id).all())

    scored = []
    for course in courses:
        enroll = enroll_counts.get(course.id, 0)
        normalized = (enroll / max_enroll) if max_enroll > 0 else 0.0
        chapters = chapter_counts.get(course.id, 0)
        completion = (completed_counts.get(course.id, 0) / chapters) if chapters else 0.0
        completion = min(completion, 1.0)
        hot_score = 0.6 * normalized + 0.4 * completion
        scored.append((course, round(hot_score, 4)))
    scored.sort(key=lambda x: (-x[1], -enroll_counts.get(x[0].id, 0), x[0].id))
    return scored[:top_k]


def _serialize(course: Course, score: Optional[float], reason: str) -> Dict:
    return {
        "course_id": course.id, "title": course.title, "subtitle": course.subtitle,
        "cover": course.cover, "difficulty": course.difficulty,
        "category_id": course.category_id,
        "category_name": course.category.name if course.category else "",
        "teacher_name": course.teacher.real_name if course.teacher else "",
        "estimated_hours": course.estimated_hours,
        "score": score, "reason": reason,
    }


def _degraded_result(db: Session, strategy: str, reason: str, top_k: int,
                     exclude: set, version: Optional[str]) -> Dict:
    hot = _hot_courses(db, exclude, top_k)
    return {
        "items": [_serialize(c, score, "热门课程：选课人数与平均完成率综合排序") for c, score in hot],
        "strategy": strategy, "degraded": True, "degrade_reason": reason,
        "model_version": version, "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "candidate_count": len(hot),
    }


def recommend_courses(db: Session, student: User, top_k: int = 10) -> Dict:
    """主入口：返回个性化推荐或带原因的降级热门推荐。"""
    if not 1 <= top_k <= MAX_TOP_K:
        raise AppError("top_k 取值范围为 1-20", 422)
    manager = _manager()
    version = manager.ncf.version

    try:
        logs = _recent_activity(db, student.id)
        enrolled = _enrolled_course_ids(db, student.id)
        published = (
            db.query(Course).options(joinedload(Course.category), joinedload(Course.teacher))
            .filter(Course.status == "published").all()
        )
        candidates = [c for c in published if c.id not in enrolled]
        if not candidates:
            return _degraded_result(db, "popularity", "no_candidate", top_k, enrolled, version)
        if len(logs) < MIN_BEHAVIOR_FOR_PERSONALIZED:
            return _degraded_result(db, "popularity", "cold_start", top_k, enrolled, version)
        if not manager.ncf_ready:
            return _degraded_result(db, "popularity", "model_unavailable", top_k, enrolled, version)
        if str(int(student.id)) not in manager.mapping.get("user_id_to_index", {}):
            return _degraded_result(db, "popularity", "unknown_user", top_k, enrolled, version)

        raw_category_map = _course_category_map(db)
        index_map = category_index_map(raw_category_map.values())
        category_map = {course_id: index_map[category]
                        for course_id, category in raw_category_map.items() if category in index_map}
        scores = score_candidates(
            manager, student.id, logs, category_map, [c.id for c in candidates],
            cutoff_day=1.0,  # 在线推理的时间截点在未来：所有历史行为都可用。
        )
        preferred_category = top_category_preference(logs, category_map)
        category_names = {row[0]: row[1] for row in db.query(Category.id, Category.name).all()}
        ranked = sorted(candidates, key=lambda c: -scores.get(c.id, 0.0))[:top_k]
        items = []
        for course in ranked:
            same_category = course.category_id == preferred_category
            reason = ("与你近期学习偏好一致的「%s」类课程" % category_names.get(course.category_id, "")
                      if same_category else "基于历史学习行为的模型推荐")
            items.append(_serialize(course, scores.get(course.id), reason))
        return {
            "items": items, "strategy": "neumf", "degraded": False, "degrade_reason": None,
            "model_version": version, "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "candidate_count": len(candidates),
        }
    except AppError:
        raise
    except Exception:
        logger.exception("推荐推理失败，降级为热门课程")
        try:
            enrolled = _enrolled_course_ids(db, student.id)
            return _degraded_result(db, "popularity", "infer_error", top_k, enrolled, version)
        except Exception:
            logger.exception("热门课程降级同样失败")
            return {
                "items": [], "strategy": "popularity", "degraded": True,
                "degrade_reason": "infer_error", "model_version": version,
                "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "candidate_count": 0,
            }
