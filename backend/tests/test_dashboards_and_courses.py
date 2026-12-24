from sqlalchemy import text

from conftest import auth


def test_student_dashboard_is_scoped_to_current_student(client, tokens, db_session):
    response = client.get("/api/v1/student/dashboard", headers=auth(tokens["student"]))
    assert response.status_code == 200
    data = response.json()["data"]

    assert data["user"]["username"] == "student"
    assert len(data["weekly_activity"]) == 7
    assert all(point["minutes"] >= 0 for point in data["weekly_activity"])
    assert data["summary"]["active_course_count"] >= 1
    assert data["summary"]["completed_course_count"] >= 1
    assert data["my_courses"]
    assert data["continue_learning"]
    assert data["featured_courses"]

    enrolled = db_session.execute(
        text(
            "SELECT COUNT(*) FROM enrollments e JOIN users u ON u.id = e.student_id "
            "WHERE u.username = 'student' AND e.status != 'dropped'"
        )
    ).scalar()
    assert len(data["my_courses"]) == enrolled


def test_student_weekly_activity_is_not_empty(client, tokens):
    data = client.get("/api/v1/student/dashboard", headers=auth(tokens["student"])).json()["data"]
    assert sum(point["minutes"] for point in data["weekly_activity"]) > 0


def test_teacher_dashboard_only_returns_own_courses(client, tokens, db_session):
    response = client.get("/api/v1/teacher/dashboard", headers=auth(tokens["teacher"]))
    assert response.status_code == 200
    data = response.json()["data"]

    own_course_count = db_session.execute(
        text(
            "SELECT COUNT(*) FROM courses c JOIN users u ON u.id = c.teacher_id "
            "WHERE u.username = 'teacher'"
        )
    ).scalar()
    assert data["course_count"] == own_course_count
    assert len(data["courses"]) == own_course_count
    assert data["course_count"] < db_session.execute(text("SELECT COUNT(*) FROM courses")).scalar()


def test_admin_dashboard_matches_database(client, tokens, db_session):
    data = client.get("/api/v1/admin/dashboard", headers=auth(tokens["admin"])).json()["data"]
    stats = data["stats"]

    def count(sql):
        return db_session.execute(text(sql)).scalar()

    assert stats["user_total"] == count("SELECT COUNT(*) FROM users")
    assert stats["course_total"] == count("SELECT COUNT(*) FROM courses")
    assert stats["published_course_count"] == count(
        "SELECT COUNT(*) FROM courses WHERE status = 'published'"
    )
    assert stats["enrollment_count"] == count("SELECT COUNT(*) FROM enrollments")
    assert stats["assignment_count"] == count("SELECT COUNT(*) FROM assignments")
    assert stats["learning_log_count"] == count("SELECT COUNT(*) FROM learning_logs")
    assert stats["student_count"] + stats["teacher_count"] + stats["admin_count"] == stats["user_total"]
    assert sum(item["count"] for item in data["role_distribution"]) == stats["user_total"]
    assert data["recent_users"]
    assert data["system_status"]["api"] == "running"


def test_course_list_filters_and_pagination(client, tokens):
    response = client.get("/api/v1/courses", params={"page": 1, "page_size": 4}, headers=auth(tokens["student"]))
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] == 12
    assert len(data["items"]) == 4
    assert all("difficulty_label" in item for item in data["items"])

    filtered = client.get(
        "/api/v1/courses", params={"keyword": "Python"}, headers=auth(tokens["student"])
    ).json()["data"]
    assert filtered["total"] == 1
    assert filtered["items"][0]["title"] == "Python程序设计"

    by_category = client.get(
        "/api/v1/courses", params={"category_id": 1}, headers=auth(tokens["student"])
    ).json()["data"]
    assert by_category["total"] >= 1


def test_course_detail_hides_content_for_unenrolled_student(client, tokens):
    listing = client.get("/api/v1/courses", params={"page_size": 24}, headers=auth(tokens["student"])).json()["data"]
    unenrolled = next(item for item in listing["items"] if not item["is_enrolled"])
    enrolled_course = next(item for item in listing["items"] if item["is_enrolled"])

    detail = client.get("/api/v1/courses/%d" % unenrolled["id"], headers=auth(tokens["student"]))
    assert detail.status_code == 200
    body = detail.json()["data"]
    assert body["is_enrolled"] is False
    assert body["chapters"]
    assert all(chapter["content"] is None for chapter in body["chapters"])

    enrolled_detail = client.get(
        "/api/v1/courses/%d" % enrolled_course["id"], headers=auth(tokens["student"])
    ).json()["data"]
    assert enrolled_detail["is_enrolled"] is True
    assert any(chapter["content"] for chapter in enrolled_detail["chapters"])


def test_missing_course_returns_404(client, tokens):
    response = client.get("/api/v1/courses/99999", headers=auth(tokens["student"]))
    assert response.status_code == 404


def test_categories_endpoint(client):
    response = client.get("/api/v1/categories")
    assert response.status_code == 200
    assert len(response.json()["data"]) == 6
