"""Phase 03B：M6 个性化学习计划 + M4 学习行为分析接口测试。"""

from datetime import date, timedelta

import pytest
from sqlalchemy import text

from conftest import auth


@pytest.fixture(scope="module")
def student_course_id(client, tokens, seeded_db, db_session):
    course_id = db_session.execute(text(
        "SELECT course_id FROM enrollments WHERE student_id=(SELECT id FROM users WHERE username='student') "
        "AND status!='dropped' LIMIT 1")).scalar()
    db_session.rollback()
    assert course_id is not None
    return course_id


def test_study_plan_structure(client, tokens, student_course_id):
    response = client.get("/api/v1/student/study-plan", params={"daily_minutes": 60},
                          headers=auth(tokens["student"]))
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["daily_minutes"] == 60
    assert isinstance(data["schedule"], list)
    for task in data["schedule"]:
        assert task["planned_minutes"] > 0
        assert task["reason"]
    # 每天不超过每日预算
    per_day = {}
    for task in data["schedule"]:
        per_day[task["date"]] = per_day.get(task["date"], 0) + task["planned_minutes"]
    assert all(minutes <= 60 for minutes in per_day.values())


def test_study_plan_respects_completed_chapters(client, tokens, db_session):
    from app.services.study_plan_service import build_plan
    from app.models.user import User

    student = db_session.query(User).filter(User.username == "student").first()
    plan = build_plan(db_session, student, 60)
    completed = db_session.execute(text(
        "SELECT chapter_id FROM learning_progress WHERE student_id=:s AND is_completed=1"),
        {"s": student.id}).scalars().all()
    db_session.rollback()
    planned = {task["chapter_id"] for task in plan["schedule"]}
    assert not planned & set(completed)


def test_study_plan_daily_minutes_boundaries(client, tokens):
    for value, expected in ((9, 422), (10, 200), (600, 200), (601, 422)):
        response = client.get("/api/v1/student/study-plan", params={"daily_minutes": value},
                              headers=auth(tokens["student"]))
        assert response.status_code == expected, value


def test_study_plan_splits_long_chapter(client, tokens, seeded_db, db_session):
    from app.services.study_plan_service import build_plan
    from app.models.user import User

    student = db_session.query(User).filter(User.username == "student").first()
    plan = build_plan(db_session, student, 10)
    per_day = {}
    for task in plan["schedule"]:
        per_day[task["date"]] = per_day.get(task["date"], 0) + task["planned_minutes"]
    assert all(minutes <= 10 for minutes in per_day.values())
    assert any(task["split"] for task in plan["schedule"])


def test_study_plan_empty_state(db_session, monkeypatch):
    """所有章节都完成时返回空状态。"""
    from app.models.user import User
    from app.services import study_plan_service

    student = db_session.query(User).filter(User.username == "student").first()
    monkeypatch.setattr(study_plan_service, "completed_chapter_ids",
                        lambda db, sid, cids: set(db.execute(text("SELECT id FROM chapters")).scalars().all()))
    plan = study_plan_service.build_plan(db_session, student, 60)
    assert plan["empty"] is True
    assert plan["schedule"] == []
    assert plan["empty_reason"]


def test_study_plan_restricted_to_students(client, tokens):
    assert client.get("/api/v1/student/study-plan",
                      headers=auth(tokens["teacher"])).status_code == 403


def test_student_analytics(client, tokens, student_course_id):
    data = client.get("/api/v1/student/analytics", headers=auth(tokens["student"])).json()["data"]
    assert data["course_count"] >= 1
    assert len(data["last_30d_trend"]) == 30
    course = next(c for c in data["courses"] if c["course_id"] == student_course_id)
    assert 0 <= course["chapter_completion_rate"] <= 1
    assert course["total_study_minutes"] >= 0


def test_teacher_course_analytics(client, tokens, student_course_id, db_session):
    teacher_id = db_session.execute(text(
        "SELECT teacher_id FROM courses WHERE id=:c"), {"c": student_course_id}).scalar()
    db_session.rollback()
    response = client.get("/api/v1/teacher/courses/%d/analytics" % student_course_id,
                          headers=auth(tokens["teacher"]))
    if teacher_id == db_session.execute(text(
            "SELECT id FROM users WHERE username='teacher'")).scalar():
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["course_id"] == student_course_id
        assert data["student_count"] >= 1
    else:
        assert response.status_code == 403


def test_analytics_permissions(client, tokens, student_course_id):
    assert client.get("/api/v1/student/analytics", headers=auth(tokens["teacher"])).status_code == 403
    assert client.get("/api/v1/teacher/courses/%d/analytics" % student_course_id,
                      headers=auth(tokens["student"])).status_code == 403
    # 角色守卫：管理员不代表教师角色，教师接口按角色拒绝。
    assert client.get("/api/v1/teacher/courses/999999/analytics",
                      headers=auth(tokens["admin"])).status_code == 403
