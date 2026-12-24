"""M6 个性化学习计划（可解释规则 + 已有模型结果，不新增数据表）。

规则：
1. 优先安排未完成章节，保持课程内部章节顺序。
2. 已完成章节不重复安排。
3. 成绩预测风险较高的已选课程提高优先级（风险等级差/中，或置信度低时次之）。
4. 根据每日时间预算分配；超长章节允许拆分到多天。
5. 推荐但未选修的课程只作为可选建议，不自动选课。
6. 模型不可用时仍可生成基础计划。
7. 全部完成时返回空状态。
"""

from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.course import Chapter, Course, Enrollment
from app.models.learning import LearningProgress
from app.models.user import User
from app.services.progress_service import completed_chapter_ids

DEFAULT_DAILY_MINUTES = 60
DEFAULT_CHAPTER_MINUTES = 30
MAX_DAYS = 120
RISK_PRIORITY = {0: 0, 1: 1, 2: 2, 3: 3}  # 差 > 中 > 良 > 优


def _risk_for(db: Session, student: User, course_id: int) -> Optional[Dict]:
    """调用已有 M5 预测服务；任何异常都返回 None，不影响基础计划。"""
    try:
        from app.services.prediction_service import predict_course_score

        result = predict_course_score(db, student, course_id)
        return {"level": result["level"], "confidence": result["confidence"],
                "reason": result["reason"]}
    except Exception:
        return None


def _course_priority(risk: Optional[Dict]) -> int:
    if not risk or risk.get("level") is None:
        return 1  # 无预测时保持中性
    priority = RISK_PRIORITY.get(risk["level"], 1)
    if risk.get("confidence") is not None and risk["confidence"] < 0.6:
        priority += 1  # 低置信度也适当提前
    return priority


def build_plan(db: Session, student: User, daily_minutes: int = DEFAULT_DAILY_MINUTES,
               start: Optional[date] = None,
               recommended_courses: Optional[List[int]] = None) -> Dict:
    if daily_minutes < 10 or daily_minutes > 600:
        raise AppError("每日学习时间必须在 10 到 600 分钟之间", 422)
    start = start or date.today()

    enrollments = db.query(Enrollment).filter(
        Enrollment.student_id == student.id, Enrollment.status != "dropped").all()
    course_ids = [e.course_id for e in enrollments]
    courses = {c.id: c for c in db.query(Course).filter(Course.id.in_(course_ids)).all()} if course_ids else {}

    done = completed_chapter_ids(db, student.id, course_ids) if course_ids else set()
    tasks = []
    risks = {}
    for course_id in course_ids:
        risk = _risk_for(db, student, course_id)
        risks[course_id] = risk
        priority = _course_priority(risk)
        chapters = db.query(Chapter).filter(Chapter.course_id == course_id).order_by(
            Chapter.sort_order.asc(), Chapter.id.asc()).all()
        for order, chapter in enumerate(chapters):
            if chapter.id in done:
                continue
            minutes = chapter.estimated_minutes if (chapter.estimated_minutes or 0) > 0 else DEFAULT_CHAPTER_MINUTES
            reason = "未完成章节，按课程目录顺序学习"
            if priority >= 2:
                reason = "该课程预测风险较高，优先安排"
            tasks.append({
                "course_id": course_id, "course_title": courses[course_id].title,
                "chapter_id": chapter.id, "chapter_title": chapter.title,
                "chapter_order": order, "remaining_minutes": int(minutes),
                "priority": priority, "reason": reason,
            })

    # 稳定排序：风险优先，其次保持课程/章节原顺序。
    tasks.sort(key=lambda t: (-t["priority"], t["course_id"], t["chapter_order"], t["chapter_id"]))

    schedule = []
    day = start
    day_budget = daily_minutes
    sequence = 0
    for task in tasks:
        remaining = task["remaining_minutes"]
        part = 1
        while remaining > 0:
            if len(schedule) > MAX_DAYS * 10:  # 防御：保证终止
                break
            if day_budget <= 0:
                day += timedelta(days=1)
                day_budget = daily_minutes
            used = min(remaining, day_budget)
            sequence += 1
            schedule.append({
                "sequence": sequence, "date": day.isoformat(),
                "course_id": task["course_id"], "course_title": task["course_title"],
                "chapter_id": task["chapter_id"], "chapter_title": task["chapter_title"],
                "planned_minutes": used, "reason": task["reason"],
                "part": part, "split": remaining > day_budget,
            })
            remaining -= used
            day_budget -= used
            part += 1

    suggestions = []
    if recommended_courses:
        recommended = db.query(Course).filter(Course.id.in_(recommended_courses)).all()
        enrolled = set(course_ids)
        suggestions = [{"course_id": c.id, "title": c.title,
                        "reason": "模型推荐但尚未选修，可作为拓展学习（不会自动选课）"}
                       for c in recommended if c.id not in enrolled]

    expected_finish = schedule[-1]["date"] if schedule else None
    return {
        "student_id": student.id, "daily_minutes": daily_minutes,
        "start_date": start.isoformat(), "expected_finish_date": expected_finish,
        "total_tasks": len(schedule), "total_minutes": sum(s["planned_minutes"] for s in schedule),
        "empty": not schedule,
        "empty_reason": None if schedule else "所有已选课程的章节都已完成",
        "schedule": schedule, "suggestions": suggestions,
        "course_risk": {str(k): v for k, v in risks.items()},
        "model_available": any(r and r.get("level") is not None for r in risks.values()),
    }
