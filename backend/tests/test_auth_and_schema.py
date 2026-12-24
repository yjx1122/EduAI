from sqlalchemy import text

from conftest import auth, login

EXPECTED_TABLES = {
    "users",
    "categories",
    "courses",
    "chapters",
    "enrollments",
    "learning_progress",
    "learning_logs",
    "assignments",
    "submissions",
    "grades",
}


def test_health_reports_database_and_models(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0
    data = body["data"]
    assert data["status"] == "ok"
    assert data["database"]["status"] == "connected"
    assert data["database"]["type"] == "sqlite"
    # 状态必须来自真实加载结果，且只能是这几种明确取值。
    allowed = {"loaded", "not_found", "load_failed", "not_loaded"}
    assert data["models"]["ncf_recommendation"] in allowed
    assert data["models"]["mlp_grade_prediction"] in allowed
    assert data["models"]["inference_device"] == "cpu"


def test_ten_tables_exist(db_session):
    rows = db_session.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
    names = {row[0] for row in rows}
    assert EXPECTED_TABLES.issubset(names)


def test_password_is_hashed(db_session):
    rows = db_session.execute(text("SELECT password_hash FROM users")).fetchall()
    assert rows
    for (password_hash,) in rows:
        assert password_hash != "EduAI@123"
        assert password_hash.startswith("$argon2")


def test_login_returns_token_without_password_hash(client):
    response = login(client, "student")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["access_token"]
    assert data["user"]["role"] == "student"
    assert "password_hash" not in data["user"]


def test_login_with_wrong_password(client):
    response = login(client, "student", "wrong-password")
    assert response.status_code == 401
    assert response.json()["data"] is None


def test_login_with_unknown_user(client):
    response = login(client, "not-exists")
    assert response.status_code == 401


def test_disabled_account_is_rejected(client, db_session):
    username = db_session.execute(
        text("SELECT username FROM users WHERE status = 'disabled' LIMIT 1")
    ).scalar()
    assert username
    response = login(client, username)
    assert response.status_code == 403


def test_me_requires_token(client, tokens):
    assert client.get("/api/v1/auth/me").status_code == 401
    response = client.get("/api/v1/auth/me", headers=auth(tokens["student"]))
    assert response.status_code == 200
    assert response.json()["data"]["username"] == "student"


def test_invalid_token_is_rejected(client):
    response = client.get("/api/v1/auth/me", headers=auth("invalid.token.value"))
    assert response.status_code == 401


def test_role_isolation(client, tokens):
    assert client.get("/api/v1/student/dashboard", headers=auth(tokens["teacher"])).status_code == 403
    assert client.get("/api/v1/teacher/dashboard", headers=auth(tokens["student"])).status_code == 403
    assert client.get("/api/v1/admin/dashboard", headers=auth(tokens["teacher"])).status_code == 403
    assert client.get("/api/v1/admin/dashboard", headers=auth(tokens["admin"])).status_code == 200


def test_validation_error_shape(client):
    response = client.post("/api/v1/auth/login", json={"username": ""})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == 42200
    assert body["data"] is None


def test_foreign_key_enforced(db_session):
    assert db_session.execute(text("PRAGMA foreign_keys")).scalar() == 1
