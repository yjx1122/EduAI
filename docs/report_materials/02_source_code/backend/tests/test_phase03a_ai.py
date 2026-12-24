"""Phase 03A：推荐与成绩预测业务测试（使用独立测试数据库）。

区分：
- 真实接口测试：走 HTTP，使用真实数据库前置条件与真实模型。
- 内部单元测试：直接替换服务层依赖，验证降级分支（冷启动、未知用户、模型缺失、推理异常）。
"""

from types import SimpleNamespace

import pytest
from sqlalchemy import text

from app.services import recommendation_service
from app.services.prediction_service import predict_course_score
from conftest import auth


# ---------------------------------------------------------------- 推荐：真实接口
def test_recommendation_requires_login(client):
    response = client.get("/api/v1/recommendations")
    assert response.status_code == 401


def test_recommendation_rejects_non_student(client, tokens):
    response = client.get("/api/v1/recommendations", headers=auth(tokens["teacher"]))
    assert response.status_code == 403


@pytest.mark.parametrize("top_k", [0, 21, -1])
def test_recommendation_top_k_out_of_range(client, tokens, top_k):
    response = client.get("/api/v1/recommendations", params={"top_k": top_k},
                          headers=auth(tokens["student"]))
    assert response.status_code == 422


@pytest.mark.parametrize("top_k", [1, 10, 20])
def test_recommendation_top_k_boundaries(client, tokens, top_k):
    response = client.get("/api/v1/recommendations", params={"top_k": top_k},
                          headers=auth(tokens["student"]))
    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["items"]) <= top_k
    assert data["strategy"] in ("neumf", "popularity")
    assert data["model_version"] is not None
    assert data["generated_at"]


def test_recommendation_filters_enrolled_courses(client, tokens, db_session):
    response = client.get("/api/v1/recommendations", params={"top_k": 20},
                          headers=auth(tokens["student"]))
    data = response.json()["data"]
    enrolled = {row[0] for row in db_session.execute(text(
        "SELECT course_id FROM enrollments WHERE student_id=(SELECT id FROM users WHERE username='student') "
        "AND status!='dropped'"))}
    db_session.rollback()
    returned = {item["course_id"] for item in data["items"]}
    assert not enrolled & returned
    assert len(returned) == len(data["items"]), "推荐结果不得重复"


def test_recommendation_only_returns_published_courses(client, tokens, db_session):
    data = client.get("/api/v1/recommendations", params={"top_k": 20},
                      headers=auth(tokens["student"])).json()["data"]
    for item in data["items"]:
        status = db_session.execute(text("SELECT status FROM courses WHERE id=:c"),
                                    {"c": item["course_id"]}).scalar()
        db_session.rollback()
        assert status == "published"
        assert item["title"]


def test_recommendation_scores_sorted_descending(client, tokens):
    data = client.get("/api/v1/recommendations", params={"top_k": 20},
                      headers=auth(tokens["student"])).json()["data"]
    scores = [item["score"] for item in data["items"]]
    assert scores == sorted(scores, reverse=True)


# ---------------------------------------------------------------- 推荐：降级分支（单元）
class _FakeManager:
    def __init__(self, ready=True, mapping=None):
        self.ncf_ready = ready
        self.mlp_ready = ready
        self.mapping = mapping if mapping is not None else {"user_id_to_index": {"5": 0}, "course_id_to_index": {}}
        self.ncf = SimpleNamespace(model=object(), version="fake-v1", status="loaded" if ready else "not_found")
        self.mlp = SimpleNamespace(model=object(), version="fake-v1", status="loaded" if ready else "not_found")


def _student(db_session):
    from app.models.user import User

    return db_session.query(User).filter(User.username == "student").one()


def test_cold_start_with_few_behaviors(db_session, monkeypatch):
    student = _student(db_session)
    monkeypatch.setattr(recommendation_service, "_manager", lambda: _FakeManager())
    monkeypatch.setattr(recommendation_service, "_recent_activity", lambda db, sid: [{"minutes": 1.0}] * 4)
    result = recommendation_service.recommend_courses(db_session, student, 5)
    assert result["degraded"] is True
    assert result["degrade_reason"] == "cold_start"
    assert result["strategy"] == "popularity"
    assert all(item["course_id"] for item in result["items"])


def test_unknown_user_degrades(db_session, monkeypatch):
    student = _student(db_session)
    monkeypatch.setattr(recommendation_service, "_manager", lambda: _FakeManager(mapping={"user_id_to_index": {}, "course_id_to_index": {}}))
    monkeypatch.setattr(recommendation_service, "_recent_activity", lambda db, sid: [{"minutes": 1.0}] * 6)
    result = recommendation_service.recommend_courses(db_session, student, 5)
    assert result["degrade_reason"] == "unknown_user"


def test_model_unavailable_degrades(db_session, monkeypatch):
    student = _student(db_session)
    monkeypatch.setattr(recommendation_service, "_manager", lambda: _FakeManager(ready=False))
    monkeypatch.setattr(recommendation_service, "_recent_activity", lambda db, sid: [{"minutes": 1.0}] * 6)
    result = recommendation_service.recommend_courses(db_session, student, 5)
    assert result["degrade_reason"] == "model_unavailable"


def test_infer_error_degrades(db_session, monkeypatch):
    student = _student(db_session)
    monkeypatch.setattr(recommendation_service, "_manager", lambda: _FakeManager())
    monkeypatch.setattr(recommendation_service, "_recent_activity", lambda db, sid: [{"minutes": 1.0}] * 6)

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(recommendation_service, "score_candidates", boom)
    result = recommendation_service.recommend_courses(db_session, student, 5)
    assert result["degraded"] is True
    assert result["degrade_reason"] == "infer_error"


def test_no_candidates_returns_empty(db_session, monkeypatch):
    """把所有已发布课程都标记为已选，构造“没有候选课程”的场景。"""
    from app.models.course import Enrollment

    student = _student(db_session)
    course_ids = [row[0] for row in db_session.execute(text("SELECT id FROM courses WHERE status='published'"))]
    db_session.rollback()
    existing = {row[0] for row in db_session.execute(text(
        "SELECT course_id FROM enrollments WHERE student_id=:s"), {"s": student.id})}
    added = [cid for cid in course_ids if cid not in existing]
    for course_id in added:
        db_session.add(Enrollment(student_id=student.id, course_id=course_id, status="active"))
    db_session.commit()
    try:
        monkeypatch.setattr(recommendation_service, "_manager", lambda: _FakeManager())
        result = recommendation_service.recommend_courses(db_session, student, 5)
        assert result["items"] == []
        assert result["degrade_reason"] == "no_candidate"
    finally:
        db_session.execute(Enrollment.__table__.delete().where(
            Enrollment.student_id == student.id, Enrollment.course_id.in_(added)))
        db_session.commit()


# ---------------------------------------------------------------- 成绩预测
def test_prediction_requires_login(client):
    assert client.get("/api/v1/predictions/score", params={"course_id": 1}).status_code == 401


def test_prediction_rejects_non_student(client, tokens):
    response = client.get("/api/v1/predictions/score", params={"course_id": 1},
                          headers=auth(tokens["admin"]))
    assert response.status_code == 403


def test_prediction_unknown_course(client, tokens):
    response = client.get("/api/v1/predictions/score", params={"course_id": 999999},
                          headers=auth(tokens["student"]))
    assert response.status_code == 404


def test_prediction_not_enrolled(client, tokens, db_session):
    course_id = db_session.execute(text(
        "SELECT id FROM courses WHERE id NOT IN (SELECT course_id FROM enrollments "
        "WHERE student_id=(SELECT id FROM users WHERE username='student')) LIMIT 1")).scalar()
    db_session.rollback()
    response = client.get("/api/v1/predictions/score", params={"course_id": course_id},
                          headers=auth(tokens["student"]))
    assert response.status_code == 403


def test_prediction_real_inference(client, tokens, db_session):
    course_id = db_session.execute(text(
        "SELECT e.course_id FROM enrollments e WHERE e.student_id="
        "(SELECT id FROM users WHERE username='student') AND e.status!='dropped' "
        "AND e.course_id NOT IN (SELECT course_id FROM grades WHERE published_at IS NOT NULL) "
        "ORDER BY e.id LIMIT 1")).scalar()
    db_session.rollback()
    response = client.get("/api/v1/predictions/score", params={"course_id": course_id},
                          headers=auth(tokens["student"]))
    data = response.json()["data"]
    assert data["reason"] in (None, "insufficient_data")
    if data["level"] is not None:
        assert abs(sum(data["probabilities"].values()) - 1.0) < 1e-3
        assert 0.0 <= data["confidence"] <= 1.0
        assert data["advice"]
        assert data["degraded"] is False


def test_prediction_official_grade_not_used_as_input(client, tokens, db_session):
    course_id = db_session.execute(text(
        "SELECT course_id FROM grades WHERE published_at IS NOT NULL AND student_id="
        "(SELECT id FROM users WHERE username='student') LIMIT 1")).scalar()
    db_session.rollback()
    if course_id is None:
        pytest.skip("演示学生没有已公布成绩")
    data = client.get("/api/v1/predictions/score", params={"course_id": course_id},
                      headers=auth(tokens["student"])).json()["data"]
    assert data["level"] is None
    assert data["reason"] == "official_grade_published"


def test_prediction_does_not_modify_grades(client, tokens, db_session):
    before = db_session.execute(text("SELECT COUNT(*), COALESCE(SUM(total_score),0) FROM grades")).fetchone()
    db_session.rollback()
    course_id = db_session.execute(text(
        "SELECT e.course_id FROM enrollments e WHERE e.student_id="
        "(SELECT id FROM users WHERE username='student') AND e.status!='dropped' LIMIT 1")).scalar()
    db_session.rollback()
    client.get("/api/v1/predictions/score", params={"course_id": course_id}, headers=auth(tokens["student"]))
    after = db_session.execute(text("SELECT COUNT(*), COALESCE(SUM(total_score),0) FROM grades")).fetchone()
    db_session.rollback()
    assert before == after


def test_prediction_insufficient_data(client, tokens, db_session):
    """在独立测试库中构造“已选课但无学习行为”的课程。"""
    from app.models.course import Chapter, Course, Enrollment
    from datetime import datetime

    student = _student(db_session)
    course = Course(category_id=1, teacher_id=student.id, title="无学习行为测试课程",
                    difficulty="beginner", status="published", created_at=datetime.now())
    db_session.add(course)
    db_session.flush()
    db_session.add(Chapter(course_id=course.id, title="第一章", sort_order=1, estimated_minutes=10))
    db_session.add(Enrollment(student_id=student.id, course_id=course.id, status="active"))
    db_session.commit()
    try:
        data = client.get("/api/v1/predictions/score", params={"course_id": course.id},
                          headers=auth(tokens["student"])).json()["data"]
        assert data["level"] is None
        assert data["reason"] == "insufficient_data"
        assert data["advice"]
    finally:
        db_session.execute(Enrollment.__table__.delete().where(Enrollment.course_id == course.id))
        db_session.execute(Chapter.__table__.delete().where(Chapter.course_id == course.id))
        db_session.execute(Course.__table__.delete().where(Course.id == course.id))
        db_session.commit()


def test_prediction_model_unavailable(client, tokens, db_session, monkeypatch):
    from app.services import prediction_service

    manager = prediction_service._manager()
    monkeypatch.setattr(manager.mlp, "status", "not_found")
    monkeypatch.setattr(type(manager), "mlp_ready", property(lambda self: False))
    course_id = db_session.execute(text(
        "SELECT e.course_id FROM enrollments e WHERE e.student_id="
        "(SELECT id FROM users WHERE username='student') AND e.status!='dropped' "
        "AND (SELECT COUNT(*) FROM learning_logs l WHERE l.student_id=e.student_id AND l.course_id=e.course_id) >= 10 "
        "AND e.course_id NOT IN (SELECT course_id FROM grades WHERE published_at IS NOT NULL) LIMIT 1")).scalar()
    db_session.rollback()
    if course_id is None:
        pytest.skip("没有可用课程")
    data = client.get("/api/v1/predictions/score", params={"course_id": course_id},
                      headers=auth(tokens["student"])).json()["data"]
    assert data["reason"] == "model_unavailable"


def test_prediction_infer_error(client, tokens, db_session, monkeypatch):
    from app.services import prediction_service

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(prediction_service, "predict_level", boom)
    course_id = db_session.execute(text(
        "SELECT e.course_id FROM enrollments e WHERE e.student_id="
        "(SELECT id FROM users WHERE username='student') AND e.status!='dropped' "
        "AND (SELECT COUNT(*) FROM learning_logs l WHERE l.student_id=e.student_id AND l.course_id=e.course_id) >= 10 "
        "AND e.course_id NOT IN (SELECT course_id FROM grades WHERE published_at IS NOT NULL) LIMIT 1")).scalar()
    db_session.rollback()
    if course_id is None:
        pytest.skip("没有可用课程")
    data = client.get("/api/v1/predictions/score", params={"course_id": course_id},
                      headers=auth(tokens["student"])).json()["data"]
    assert data["reason"] == "infer_error"
    assert data["level"] is None
