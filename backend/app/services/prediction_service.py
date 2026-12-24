"""M5 学习成绩预测业务。

只读取当前学生的真实学习数据构造六维特征，使用训练时的标准化参数推理，
绝不修改 grades 表中的正式成绩。

样本不足（有效学习行为 < 10 条或章节完成率为 0）时返回 insufficient_data，
模型缺失返回 model_unavailable，推理异常返回 infer_error；绝不生成随机成绩。
"""

import logging
from datetime import datetime
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.assessment import Assignment, Grade, Submission
from app.models.course import Chapter, Course, Enrollment
from app.models.learning import LearningLog, LearningProgress
from app.models.user import User
from ml.data.feature_engineering import six_dim_features
from ml.inference.predictor import generate_learning_advice, predict_level

logger = logging.getLogger("eduai.prediction")

MIN_BEHAVIOR_EVENTS = 10


def _manager():
    from app.services.model_runtime import get_backend_model_manager

    return get_backend_model_manager()


def _build_features(db: Session, student: User, course: Course) -> Dict:
    """从业务库读取真实事件，复用与训练相同的特征函数（ml/data/feature_engineering.py）。"""
    now = datetime.now()
    chapter_ids = [row[0] for row in db.query(Chapter.id).filter(Chapter.course_id == course.id).all()]
    chapter_count = len(chapter_ids)
    logs = (
        db.query(LearningLog)
        .filter(LearningLog.student_id == student.id, LearningLog.course_id == course.id)
        .order_by(LearningLog.created_at.asc(), LearningLog.id.asc())
        .all()
    )
    # 在线推理以“现在”为时间截点：day = 事件距今天数（今天为 0，过去为负）。
    today = now.date()
    log_dicts = [{
        "course_id": log.course_id,
        "chapter_index": log.chapter_id or 0,
        "day": float(((log.created_at or now).date() - today).days),
        "minutes": max(0, log.duration_seconds or 0) / 60.0,
    } for log in logs]

    completed = 0
    if chapter_ids:
        completed = (
            db.query(LearningProgress)
            .filter(LearningProgress.student_id == student.id,
                    LearningProgress.chapter_id.in_(chapter_ids),
                    LearningProgress.is_completed.is_(True))
            .count())

    assignments = db.query(Assignment).filter(
        Assignment.course_id == course.id, Assignment.status == "published").all()
    assignment_ids = [a.id for a in assignments]
    submissions_rows = (
        db.query(Submission).filter(Submission.student_id == student.id,
                                    Submission.assignment_id.in_(assignment_ids)).all()
        if assignment_ids else [])
    assignment_dicts = [{"assignment_key": str(a.id), "release_day": -10_000.0} for a in assignments]
    submission_dicts = [{
        "assignment_key": str(s.assignment_id),
        "submitted": s.status in ("submitted", "late", "graded"),
        "submitted_day": -10_000.0 if s.submitted_at else None,
        "graded_day": -10_000.0 if s.graded_at else None,
        "score": s.score,
        "score_ratio": None,
    } for s in submissions_rows]
    total_scores = {a.id: a.total_score for a in assignments}
    for item in submission_dicts:
        assignment = total_scores.get(int(item["assignment_key"]))
        if item["score"] is not None and assignment:
            item["score_ratio"] = float(item["score"]) / float(assignment)

    features = six_dim_features(
        log_dicts, chapter_count, assignment_dicts, submission_dicts, cutoff=1.0,
        completed_chapters=completed)
    return {
        "features": features,
        "behavior_count": len(logs),
        "completed_ratio": features["completed_chapter_ratio"],
        "chapter_count": chapter_count,
    }


def _empty_result(course: Course, reason: str, version: Optional[str], features: Optional[Dict] = None) -> Dict:
    return {
        "course_id": course.id, "course_title": course.title, "level": None,
        "level_label": None, "confidence": None, "probabilities": None,
        "features": features, "advice": _advice_for_reason(reason), "model_version": version,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "degraded": True, "reason": reason,
    }


def _advice_for_reason(reason: str) -> List[str]:
    if reason == "insufficient_data":
        return ["学习记录不足：请先在线学习至少 10 条有效行为并完成部分章节后再预测。"]
    if reason == "model_unavailable":
        return ["成绩预测模型当前不可用，请稍后再试。"]
    if reason == "infer_error":
        return ["预测过程出现异常，请稍后重试。"]
    return []


def predict_course_score(db: Session, student: User, course_id: int) -> Dict:
    """主入口：校验 -> 构造特征 -> 标准化 -> MLP 推理 -> 建议。"""
    course = db.query(Course).filter(Course.id == course_id).first()
    if course is None:
        raise AppError("课程不存在", 404)
    enrollment = db.query(Enrollment).filter(
        Enrollment.student_id == student.id, Enrollment.course_id == course_id,
        Enrollment.status != "dropped").first()
    if enrollment is None:
        raise AppError("你尚未选修该课程", 403)
    manager = _manager()
    version = manager.mlp.version

    grade = db.query(Grade).filter(
        Grade.student_id == student.id, Grade.course_id == course_id,
        Grade.published_at.isnot(None)).first()
    built = _build_features(db, student, course)
    if grade is not None:
        result = _empty_result(course, "official_grade_published", version, built["features"])
        result["advice"] = [
            "该课程正式成绩已公布（总分 %s），请前往成绩页面查看，预测结果不替代正式成绩。"
            % (grade.total_score if grade.total_score is not None else "-")
        ]
        return result
    if built["behavior_count"] < MIN_BEHAVIOR_EVENTS or built["completed_ratio"] <= 0:
        return _empty_result(course, "insufficient_data", version, built["features"])
    if not manager.mlp_ready:
        return _empty_result(course, "model_unavailable", version, built["features"])

    try:
        prediction = predict_level(manager, built["features"])
    except Exception:
        logger.exception("成绩预测推理失败")
        return _empty_result(course, "infer_error", version, built["features"])

    advice = generate_learning_advice(built["features"], prediction["confidence"])
    return {
        "course_id": course.id, "course_title": course.title,
        "level": prediction["level"], "level_label": prediction["level_label"],
        "confidence": prediction["confidence"], "probabilities": prediction["probabilities"],
        "features": built["features"], "advice": advice["advice"],
        "advice_detail": advice, "model_version": version,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "degraded": False, "reason": None,
    }
