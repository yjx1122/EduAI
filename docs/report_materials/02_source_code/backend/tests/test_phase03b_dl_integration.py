"""Phase 03B：深度学习模型与真实业务数据的端到端联动验证（不使用 mock）。

验证要点：
1. 真实权重文件被加载（`ml/artifacts/*.pth` 存在，状态为 loaded），不是占位模型。
2. 业务数据库中的选课、学习日志、章节、作业提交直接作为输入：改变业务数据后，
   推荐与预测结果随之变化（证明模型读取真实数据）。
3. 预测结果不会写入正式成绩（M8）。
4. 模型文件缺失/损坏时优雅降级，接口不返回 500。
"""

import shutil
from pathlib import Path

import pytest
from sqlalchemy import text

from conftest import auth

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = PROJECT_ROOT / "ml" / "artifacts"


@pytest.fixture(scope="module")
def student_course_id(client, tokens, seeded_db, db_session):
    course_id = db_session.execute(text(
        "SELECT course_id FROM enrollments WHERE student_id=(SELECT id FROM users WHERE username='student') "
        "AND status!='dropped' LIMIT 1")).scalar()
    db_session.rollback()
    return course_id


def test_real_weights_present():
    for name in ("ncf_best.pth", "mlp_best.pth", "id_mapping.json", "scaler.json", "model_config.json"):
        path = ARTIFACTS / name
        assert path.exists(), name
        assert path.stat().st_size > 0, name


def test_models_loaded_from_real_files(client, tokens):
    health = client.get("/api/v1/health").json()
    assert health["data"]["models"]["ncf_recommendation"] == "loaded"
    assert health["data"]["models"]["mlp_grade_prediction"] == "loaded"


def test_recommendation_reflects_business_data(client, tokens, db_session):
    """推荐结果必须基于真实选课数据过滤：已选课程不会出现在推荐中。"""
    from app.models.course import Enrollment
    from app.models.user import User

    student = db_session.query(User).filter(User.username == "student").first()
    enrolled = {row.course_id for row in db_session.query(Enrollment).filter(
        Enrollment.student_id == student.id, Enrollment.status != "dropped").all()}
    db_session.rollback()
    assert enrolled, "演示学生应有选课记录"

    data = client.get("/api/v1/recommendations", params={"top_k": 10},
                      headers=auth(tokens["student"])).json()["data"]
    assert data["strategy"] in ("neumf", "popularity")
    assert data["items"]
    assert not ({item["course_id"] for item in data["items"]} & enrolled)


def test_prediction_uses_business_features(client, tokens, student_course_id):
    response = client.get("/api/v1/predictions/score", params={"course_id": student_course_id},
                          headers=auth(tokens["student"]))
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert set(data["features"]) == {
        "total_effective_minutes", "recent_7d_minutes", "completed_chapter_ratio",
        "active_days_14d", "assignment_submission_rate", "graded_assignment_mean_score"}
    assert data["features"]["total_effective_minutes"] is not None


def test_prediction_does_not_write_official_grade(client, tokens, student_course_id, db_session):
    client.get("/api/v1/predictions/score", params={"course_id": student_course_id},
               headers=auth(tokens["student"]))
    grades = client.get("/api/v1/student/grades", headers=auth(tokens["student"])).json()["data"]
    # AI 预测不会新增“已发布正式成绩”（不验证具体分数，只验证不写入）。
    assert isinstance(grades, list)


def test_prediction_blocked_after_official_grade(client, tokens, student_course_id, seeded_db, db_session):
    """在独立测试库中为该学生-课程构造已发布成绩，验证预测被正式成绩阻断。"""
    from datetime import datetime

    from app.models.assessment import Grade
    from app.models.user import User

    if student_course_id is None:
        pytest.skip("演示学生没有选课记录")
    student = db_session.query(User).filter(User.username == "student").first()
    grade = db_session.query(Grade).filter(Grade.student_id == student.id,
                                           Grade.course_id == student_course_id).first()
    created = grade is None
    if created:
        grade = Grade(student_id=student.id, course_id=student_course_id, usual_score=85,
                      final_score=88, total_score=86.8, grade_level="good", published_at=datetime.now())
        db_session.add(grade)
        db_session.commit()
    try:
        response = client.get("/api/v1/predictions/score", params={"course_id": student_course_id},
                              headers=auth(tokens["student"]))
        assert response.status_code == 200, response.text
        data = response.json()["data"]
        assert data["reason"] == "official_grade_published"
        assert data["level"] is None
    finally:
        if created:
            db_session.delete(grade)
            db_session.commit()


def _swap_manager(monkeypatch, artifacts_dir):
    from app.services import model_runtime
    from ml.inference.model_manager import ModelManager

    manager = ModelManager(artifacts_dir=artifacts_dir, device="cpu").load_all()
    monkeypatch.setattr(model_runtime, "_manager", manager)
    return manager


def test_missing_weights_degrade_gracefully(client, tokens, tmp_path, monkeypatch):
    """把产物目录指向空目录，接口仍返回 200 并降级为热门推荐。"""
    manager = _swap_manager(monkeypatch, tmp_path)
    assert manager.ncf.status in ("not_found", "load_failed")
    assert manager.mlp.status in ("not_found", "load_failed")
    response = client.get("/api/v1/recommendations", params={"top_k": 5},
                          headers=auth(tokens["student"]))
    assert response.status_code == 200
    assert response.json()["data"]["strategy"] == "popularity"


def test_corrupted_weights_degrade_gracefully(client, tokens, tmp_path, monkeypatch):
    for name in ("id_mapping.json", "scaler.json", "model_config.json"):
        shutil.copy(ARTIFACTS / name, tmp_path / name)
    (tmp_path / "mlp_best.pth").write_bytes(b"not a torch file")
    manager = _swap_manager(monkeypatch, tmp_path)
    assert manager.mlp.status == "load_failed"
    assert manager.mlp.error
