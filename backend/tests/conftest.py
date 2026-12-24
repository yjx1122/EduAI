import os
import sys
from pathlib import Path

import pytest

BASE_DIR = Path(__file__).resolve().parents[2]
TEST_DB = BASE_DIR / "data" / "test_eduai.db"

# 必须在导入 app 之前指定独立测试数据库，避免影响演示数据。
os.environ["DATABASE_URL"] = "sqlite:///" + str(TEST_DB).replace("\\", "/")
os.environ["JWT_SECRET"] = "test-only-secret-do-not-use-in-production"

sys.path.insert(0, str(BASE_DIR / "backend"))
sys.path.insert(0, str(BASE_DIR / "scripts"))


@pytest.fixture(scope="session")
def seeded_db(tmp_path_factory):
    if TEST_DB.exists():
        TEST_DB.unlink()

    import seed_data

    marker = tmp_path_factory.mktemp("seed-marker") / ".demo_seeded"
    seed_data.MARKER_FILE = marker
    counts = seed_data.seed_demo_data(force=True)
    yield counts

    from app.core.database import engine

    engine.dispose()
    if TEST_DB.exists():
        TEST_DB.unlink()


@pytest.fixture(scope="session")
def client(seeded_db):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def db_session(seeded_db):
    from app.core.database import SessionLocal

    session = SessionLocal()
    yield session
    session.close()


def login(client, username, password="EduAI@123"):
    return client.post("/api/v1/auth/login", json={"username": username, "password": password})


@pytest.fixture(scope="session")
def tokens(client):
    result = {}
    for role, username in (("student", "student"), ("teacher", "teacher"), ("admin", "admin")):
        response = login(client, username)
        assert response.status_code == 200, response.text
        result[role] = response.json()["data"]["access_token"]
    return result


def auth(token):
    return {"Authorization": "Bearer %s" % token}
