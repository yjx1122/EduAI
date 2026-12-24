"""Phase 03B：M8 正式成绩管理测试。

覆盖纯计算函数的边界值与等级划分、草稿保存、发布校验、权限、学生只读查询。
"""

import pytest

from conftest import auth
from app.services.grade_service import calculate_final_score, get_grade_level


# ---------------------------------------------------------------- 纯函数
@pytest.mark.parametrize("usual,final,expected", [
    (0, 0, 0.0),
    (100, 100, 100.0),
    (90, 80, 84.0),
    (60, 50, 54.0),
    (85.5, 92.5, 89.7),   # 34.2 + 55.5 = 89.7
    (85, 92, 89.2),
    (88.9, 90.1, 89.62),  # 35.56 + 54.06
    (70, 70, 70.0),
])
def test_calculate_final_score(usual, final, expected):
    assert calculate_final_score(usual, final) == pytest.approx(expected, abs=0.011)


def test_calculate_final_score_rounding_half_up():
    """0.4*89.95 + 0.6*x 出现 .005 时按四舍五入进位，而不是银行家舍入。"""
    # 89.975 -> 89.975*0.4=35.99; x such that total ends in .005
    total = calculate_final_score(89.9875, 89.9875)
    assert total == 89.99


@pytest.mark.parametrize("usual,final", [(-0.1, 50), (50, -0.1), (100.1, 50), (50, 100.1),
                                         (None, 50), (50, None)])
def test_calculate_final_score_invalid(usual, final):
    with pytest.raises(ValueError):
        calculate_final_score(usual, final)


@pytest.mark.parametrize("score,level", [
    (0, "poor"), (59.99, "poor"), (60, "poor"), (69.99, "poor"),
    (70, "medium"), (79.99, "medium"),
    (80, "good"), (89.99, "good"),
    (90, "excellent"), (100, "excellent"),
])
def test_grade_level_boundaries(score, level):
    assert get_grade_level(score) == level


def test_grade_level_uses_rounded_score():
    """89.996 先舍入为 90.00，应判为优秀。"""
    assert get_grade_level(89.996) == "excellent"
    assert get_grade_level(69.996) == "medium"


def test_grade_level_none():
    assert get_grade_level(None) is None


# ---------------------------------------------------------------- 接口
@pytest.fixture(scope="module")
def course_and_student(client, tokens, seeded_db, db_session):
    from sqlalchemy import text

    course_id = db_session.execute(text(
        "SELECT id FROM courses WHERE teacher_id=(SELECT id FROM users WHERE username='teacher') LIMIT 1")).scalar()
    student_id = db_session.execute(text("SELECT id FROM users WHERE username='student'")).scalar()
    db_session.rollback()
    client.post("/api/v1/courses/%d/enroll" % course_id, headers=auth(tokens["student"]))
    return course_id, student_id


def test_save_draft_and_publish(client, tokens, course_and_student):
    course_id, student_id = course_and_student
    draft = client.put("/api/v1/teacher/grades", headers=auth(tokens["teacher"]),
                       json={"course_id": course_id, "student_id": student_id,
                             "usual_score": 90, "final_score": 80})
    assert draft.status_code == 200, draft.text
    assert draft.json()["data"]["total_score"] == pytest.approx(84.0)
    assert draft.json()["data"]["published"] is False

    published = client.post("/api/v1/teacher/grades/publish", headers=auth(tokens["teacher"]),
                            json={"course_id": course_id, "student_id": student_id})
    assert published.status_code == 200
    assert published.json()["data"]["published"] is True
    assert published.json()["data"]["grade_level_label"] == "良好"


def test_cannot_modify_published_grade(client, tokens, course_and_student):
    course_id, student_id = course_and_student
    response = client.put("/api/v1/teacher/grades", headers=auth(tokens["teacher"]),
                          json={"course_id": course_id, "student_id": student_id,
                                "usual_score": 10, "final_score": 10})
    assert response.status_code == 409


def test_publish_requires_both_scores(client, tokens, course_and_student, db_session):
    from sqlalchemy import text

    course_id, _ = course_and_student
    probe_id = db_session.execute(text("SELECT id FROM users WHERE username='unenrolled_probe'")).scalar()
    db_session.rollback()
    if probe_id is None:
        pytest.skip("缺少探针学生")
    client.post("/api/v1/courses/%d/enroll" % course_id,
                headers=auth(client.post("/api/v1/auth/login",
                                         json={"username": "unenrolled_probe",
                                               "password": "Probe@12345"}).json()["data"]["access_token"]))
    client.put("/api/v1/teacher/grades", headers=auth(tokens["teacher"]),
               json={"course_id": course_id, "student_id": probe_id, "usual_score": 70})
    response = client.post("/api/v1/teacher/grades/publish", headers=auth(tokens["teacher"]),
                           json={"course_id": course_id, "student_id": probe_id})
    assert response.status_code == 409


def test_grade_permissions(client, tokens, course_and_student):
    course_id, student_id = course_and_student
    assert client.put("/api/v1/teacher/grades", headers=auth(tokens["student"]),
                      json={"course_id": course_id, "student_id": student_id,
                            "usual_score": 1, "final_score": 1}).status_code == 403
    assert client.get("/api/v1/teacher/courses/%d/grades" % course_id,
                      headers=auth(tokens["student"])).status_code == 403


def test_score_range_validated(client, tokens, course_and_student):
    course_id, student_id = course_and_student
    for value in (-1, 101, float("nan"), float("inf")):
        response = client.put("/api/v1/teacher/grades", headers=auth(tokens["teacher"]),
                              json={"course_id": course_id, "student_id": student_id,
                                    "usual_score": value, "final_score": 50})
        assert response.status_code == 422, (value, response.text)


def test_student_reads_only_published(client, tokens, course_and_student):
    grades = client.get("/api/v1/student/grades", headers=auth(tokens["student"])).json()["data"]
    assert all(item["total_score"] is not None for item in grades)
    course_id, _ = course_and_student
    assert any(item["course_id"] == course_id for item in grades)


def test_course_statistics(client, tokens, course_and_student):
    course_id, _ = course_and_student
    stats = client.get("/api/v1/teacher/courses/%d/grades/statistics" % course_id,
                       headers=auth(tokens["teacher"])).json()["data"]
    assert stats["course_id"] == course_id
    assert stats["published_count"] >= 1
    assert stats["average"] is not None
    assert sum(stats["distribution"].values()) == stats["published_count"]
