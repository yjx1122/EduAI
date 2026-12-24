import itertools
import uuid
from datetime import datetime, timedelta

import pytest
from sqlalchemy import bindparam, text

from conftest import auth

# 每条测试事件使用互不重叠的过去时间段，避免跨测试触发重叠校验。
_slot = itertools.count(1)
_cursor = None  # 懒加载：在 [最早日志, 现在] 之间寻找空闲时间段


def _occupied_intervals():
    """读取独立测试库中已有的学习时间段（只读），用于避开演示数据。"""
    import sqlite3

    from conftest import TEST_DB

    if not TEST_DB.exists():
        return []
    connection = sqlite3.connect("file:%s?mode=ro" % TEST_DB.as_posix(), uri=True)
    try:
        rows = connection.execute(
            "SELECT started_at, ended_at FROM learning_logs WHERE started_at IS NOT NULL AND ended_at IS NOT NULL"
        ).fetchall()
    finally:
        connection.close()
    intervals = []
    for started, ended in rows:
        intervals.append((datetime.fromisoformat(str(started)), datetime.fromisoformat(str(ended))))
    return sorted(intervals)


def _next_free_window(seconds):
    """从 11 小时 50 分前开始向后寻找不与任何已有记录重叠的窗口（补报最多 12 小时）。"""
    global _cursor
    if _cursor is None:
        _cursor = _now() - timedelta(hours=11, minutes=50)
        intervals = _occupied_intervals()
    else:
        intervals = []
    intervals = intervals + getattr(_next_free_window, "allocated", [])
    started = _cursor
    while True:
        ended = started + timedelta(seconds=seconds)
        conflict = next(((a, b) for a, b in intervals if a < ended and b > started), None)
        if conflict is None:
            break
        started = conflict[1] + timedelta(seconds=1)
    _next_free_window.allocated = getattr(_next_free_window, "allocated", []) + [(started, ended)]
    _cursor = ended + timedelta(seconds=1)
    return started, ended


def _event_id():
    return "evt-" + uuid.uuid4().hex[:20]


def _now():
    return datetime.now()


def _iso(value):
    return value.isoformat(timespec="seconds")


def _window(seconds):
    """分配与已有学习记录及本测试内其他事件都不重叠的时间窗口。"""
    next(_slot)  # 保留计数器，便于调试时观察调用顺序
    return _next_free_window(seconds)


def _event_payload(course_id, chapter_id, seconds=30, event_id=None, started=None, ended=None):
    if ended is None and started is None:
        started, ended = _window(seconds)
    ended = ended or _now()
    started = started or (ended - timedelta(seconds=seconds))
    return {
        "event_id": event_id or _event_id(),
        "course_id": course_id,
        "chapter_id": chapter_id,
        "duration_seconds": seconds,
        "started_at": _iso(started),
        "ended_at": _iso(ended),
    }


@pytest.fixture(scope="module")
def student_course(client, tokens):
    """演示学生已选课程中章节多于 2 个的一门。"""
    listing = client.get(
        "/api/v1/courses", params={"page_size": 24}, headers=auth(tokens["student"])
    ).json()["data"]
    for item in listing["items"]:
        if item["is_enrolled"] and item["chapter_count"] >= 3:
            return item
    raise AssertionError("演示学生没有合适的已选课程")


@pytest.fixture(scope="module")
def student_chapters(client, tokens, student_course):
    detail = client.get(
        "/api/v1/courses/%d" % student_course["id"], headers=auth(tokens["student"])
    ).json()["data"]
    return detail["chapters"]


# ---------------------------------------------------------------- 教师课程
@pytest.fixture(scope="module")
def created_course(client, tokens):
    response = client.post(
        "/api/v1/teacher/courses",
        json={
            "title": "测试课程-自动化",
            "subtitle": "pytest 创建",
            "description": "用于自动化测试的课程",
            "category_id": 1,
            "difficulty": "beginner",
            "estimated_hours": 6,
            "cover": "/assets/covers/python.svg",
        },
        headers=auth(tokens["teacher"]),
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_teacher_creates_draft_course(created_course):
    assert created_course["status"] == "draft"
    assert created_course["id"] > 0


def test_teacher_updates_own_course(client, tokens, created_course):
    response = client.patch(
        "/api/v1/teacher/courses/%d" % created_course["id"],
        json={"title": "测试课程-已编辑", "estimated_hours": 8},
        headers=auth(tokens["teacher"]),
    )
    assert response.status_code == 200
    assert response.json()["data"]["title"] == "测试课程-已编辑"


def test_teacher_cannot_edit_other_teacher_course(client, tokens, db_session):
    other_course_id = db_session.execute(
        text(
            "SELECT c.id FROM courses c JOIN users u ON u.id = c.teacher_id "
            "WHERE u.username != 'teacher' LIMIT 1"
        )
    ).scalar()
    response = client.patch(
        "/api/v1/teacher/courses/%d" % other_course_id,
        json={"title": "越权修改"},
        headers=auth(tokens["teacher"]),
    )
    assert response.status_code == 403


def test_chapter_crud_and_order(client, tokens, created_course):
    course_id = created_course["id"]
    ids = []
    for index in range(3):
        response = client.post(
            "/api/v1/teacher/courses/%d/chapters" % course_id,
            json={
                "title": "第 %d 章" % (index + 1),
                "content": "# 标题\n\n这是第 %d 章的真实内容。\n\n```python\nprint(%d)\n```" % (index + 1, index + 1),
                "estimated_minutes": 20,
            },
            headers=auth(tokens["teacher"]),
        )
        assert response.status_code == 200, response.text
        ids.append(response.json()["data"]["id"])

    update = client.patch(
        "/api/v1/teacher/chapters/%d" % ids[0],
        json={"content": "# 修改后\n\n内容已更新。"},
        headers=auth(tokens["teacher"]),
    )
    assert update.status_code == 200

    reversed_ids = list(reversed(ids))
    order = client.put(
        "/api/v1/teacher/courses/%d/chapters/order" % course_id,
        json={"chapter_ids": reversed_ids},
        headers=auth(tokens["teacher"]),
    )
    assert order.status_code == 200
    assert order.json()["data"]["order"] == reversed_ids

    # 不完整的顺序列表必须被拒绝
    bad = client.put(
        "/api/v1/teacher/courses/%d/chapters/order" % course_id,
        json={"chapter_ids": reversed_ids[:2]},
        headers=auth(tokens["teacher"]),
    )
    assert bad.status_code == 422


def test_chapter_rejects_wrong_course(client, tokens, created_course, db_session):
    foreign_chapter = db_session.execute(
        text(
            "SELECT c.id FROM chapters c JOIN courses co ON co.id = c.course_id "
            "JOIN users u ON u.id = co.teacher_id WHERE u.username != 'teacher' LIMIT 1"
        )
    ).scalar()
    response = client.patch(
        "/api/v1/teacher/chapters/%d" % foreign_chapter,
        json={"title": "越权"},
        headers=auth(tokens["teacher"]),
    )
    assert response.status_code == 403


def test_empty_course_cannot_publish(client, tokens):
    empty = client.post(
        "/api/v1/teacher/courses",
        json={"title": "空课程", "description": "没有章节", "category_id": 1},
        headers=auth(tokens["teacher"]),
    ).json()["data"]
    response = client.post(
        "/api/v1/teacher/courses/%d/publish" % empty["id"], headers=auth(tokens["teacher"])
    )
    assert response.status_code == 409
    assert "发布条件" in response.json()["message"]


def test_valid_course_can_publish(client, tokens, created_course):
    response = client.post(
        "/api/v1/teacher/courses/%d/publish" % created_course["id"], headers=auth(tokens["teacher"])
    )
    assert response.status_code == 200
    assert response.json()["data"]["status"] == "published"


def test_archive_course(client, tokens, created_course):
    response = client.post(
        "/api/v1/teacher/courses/%d/archive" % created_course["id"], headers=auth(tokens["teacher"])
    )
    assert response.status_code == 200
    assert response.json()["data"]["status"] == "archived"


def test_learned_chapter_cannot_be_deleted(client, tokens, db_session):
    learned_chapter = db_session.execute(
        text(
            "SELECT DISTINCT lp.chapter_id FROM learning_progress lp "
            "JOIN chapters c ON c.id = lp.chapter_id "
            "JOIN courses co ON co.id = c.course_id "
            "JOIN users u ON u.id = co.teacher_id WHERE u.username = 'teacher' LIMIT 1"
        )
    ).scalar()
    if learned_chapter is None:
        pytest.skip("教师课程暂无学习记录")
    response = client.delete("/api/v1/teacher/chapters/%d" % learned_chapter, headers=auth(tokens["teacher"]))
    assert response.status_code == 409


def test_course_with_records_cannot_be_deleted(client, tokens, db_session):
    course_id = db_session.execute(
        text(
            "SELECT DISTINCT c.id FROM courses c JOIN enrollments e ON e.course_id = c.id "
            "JOIN users u ON u.id = c.teacher_id WHERE u.username = 'teacher' LIMIT 1"
        )
    ).scalar()
    response = client.delete("/api/v1/teacher/courses/%d" % course_id, headers=auth(tokens["teacher"]))
    assert response.status_code == 409


# ---------------------------------------------------------------- 选课
def test_student_enrolls_and_repeat_is_safe(client, tokens, db_session):
    course_id = db_session.execute(
        text(
            "SELECT c.id FROM courses c WHERE c.status = 'published' AND NOT EXISTS "
            "(SELECT 1 FROM enrollments e JOIN users u ON u.id = e.student_id "
            "WHERE e.course_id = c.id AND u.username = 'student') LIMIT 1"
        )
    ).scalar()
    assert course_id
    first = client.post("/api/v1/courses/%d/enroll" % course_id, headers=auth(tokens["student"]))
    assert first.status_code == 200
    second = client.post("/api/v1/courses/%d/enroll" % course_id, headers=auth(tokens["student"]))
    assert second.status_code == 200
    count = db_session.execute(
        text("SELECT COUNT(*) FROM enrollments e JOIN users u ON u.id = e.student_id WHERE u.username='student' AND e.course_id=:c"),
        {"c": course_id},
    ).scalar()
    assert count == 1


def test_draft_and_archived_course_cannot_enroll(client, tokens, created_course):
    # created_course 现在处于 archived 状态
    response = client.post(
        "/api/v1/courses/%d/enroll" % created_course["id"], headers=auth(tokens["student"])
    )
    assert response.status_code == 409


def test_teacher_cannot_enroll(client, tokens, student_course):
    response = client.post(
        "/api/v1/courses/%d/enroll" % student_course["id"], headers=auth(tokens["teacher"])
    )
    assert response.status_code == 403


def test_drop_and_reenroll_keeps_history(client, tokens, db_session):
    course_id = db_session.execute(
        text(
            "SELECT e.course_id FROM enrollments e JOIN users u ON u.id = e.student_id "
            "WHERE u.username = 'student' AND e.status = 'active' AND NOT EXISTS "
            "(SELECT 1 FROM submissions s JOIN assignments a ON a.id = s.assignment_id "
            "WHERE s.student_id = u.id AND a.course_id = e.course_id) LIMIT 1"
        )
    ).scalar()
    assert course_id
    before = db_session.execute(
        text("SELECT COUNT(*) FROM learning_progress lp JOIN chapters c ON c.id=lp.chapter_id "
             "WHERE c.course_id=:c AND lp.student_id=(SELECT id FROM users WHERE username='student')"),
        {"c": course_id},
    ).scalar()
    dropped = client.delete("/api/v1/courses/%d/enrollment" % course_id, headers=auth(tokens["student"]))
    assert dropped.status_code == 200

    reenrolled = client.post("/api/v1/courses/%d/enroll" % course_id, headers=auth(tokens["student"]))
    assert reenrolled.status_code == 200
    after = db_session.execute(
        text("SELECT COUNT(*) FROM learning_progress lp JOIN chapters c ON c.id=lp.chapter_id "
             "WHERE c.course_id=:c AND lp.student_id=(SELECT id FROM users WHERE username='student')"),
        {"c": course_id},
    ).scalar()
    assert after == before


def test_drop_blocked_by_grade(client, tokens, db_session):
    course_id = db_session.execute(
        text("SELECT g.course_id FROM grades g JOIN users u ON u.id=g.student_id WHERE u.username='student' LIMIT 1")
    ).scalar()
    response = client.delete("/api/v1/courses/%d/enrollment" % course_id, headers=auth(tokens["student"]))
    assert response.status_code == 409


# ---------------------------------------------------------------- 学习业务
def test_unenrolled_student_cannot_read_content(client, tokens, db_session):
    course_id = db_session.execute(
        text(
            "SELECT c.id FROM courses c WHERE c.status='published' AND NOT EXISTS "
            "(SELECT 1 FROM enrollments e JOIN users u ON u.id=e.student_id "
            "WHERE e.course_id=c.id AND u.username='student' AND e.status!='dropped') LIMIT 1"
        )
    ).scalar()
    chapter_id = db_session.execute(
        text("SELECT id FROM chapters WHERE course_id=:c LIMIT 1"), {"c": course_id}
    ).scalar()
    response = client.get(
        "/api/v1/learning/courses/%d/chapters/%d" % (course_id, chapter_id), headers=auth(tokens["student"])
    )
    assert response.status_code == 403


def test_enrolled_student_reads_content(client, tokens, student_course, student_chapters):
    response = client.get(
        "/api/v1/learning/courses/%d/chapters/%d" % (student_course["id"], student_chapters[0]["id"]),
        headers=auth(tokens["student"]),
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["chapter"]["content"]
    assert len(data["chapters"]) == student_course["chapter_count"]
    assert data["course"]["id"] == student_course["id"]


def test_learning_event_updates_seconds(client, tokens, student_course, student_chapters, db_session):
    chapter_id = student_chapters[1]["id"]
    before = client.get(
        "/api/v1/learning/courses/%d/chapters/%d" % (student_course["id"], chapter_id),
        headers=auth(tokens["student"]),
    ).json()["data"]["course"]["total_study_seconds"]
    payload = _event_payload(student_course["id"], chapter_id, 30)
    response = client.post("/api/v1/learning/events", json=payload, headers=auth(tokens["student"]))
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    assert result["accepted_seconds"] == 30
    assert result["total_study_seconds"] >= before + 30


def test_duplicate_event_not_double_counted(client, tokens, student_course, student_chapters):
    chapter_id = student_chapters[1]["id"]
    payload = _event_payload(student_course["id"], chapter_id, 25)
    first = client.post("/api/v1/learning/events", json=payload, headers=auth(tokens["student"])).json()["data"]
    second = client.post("/api/v1/learning/events", json=payload, headers=auth(tokens["student"])).json()["data"]
    assert second["duplicate"] is True
    assert second["accepted_seconds"] == 0
    assert second["total_study_seconds"] == first["total_study_seconds"]


def test_same_event_id_different_content_rejected(client, tokens, student_course, student_chapters):
    event_id = _event_id()
    payload = _event_payload(student_course["id"], student_chapters[1]["id"], 20, event_id=event_id)
    assert client.post("/api/v1/learning/events", json=payload, headers=auth(tokens["student"])).status_code == 200
    other = _event_payload(student_course["id"], student_chapters[2]["id"], 20, event_id=event_id)
    response = client.post("/api/v1/learning/events", json=other, headers=auth(tokens["student"]))
    assert response.status_code == 409


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p.update(duration_seconds=0),
        lambda p: p.update(duration_seconds=-5),
        lambda p: p.update(duration_seconds=500),
        lambda p: p.update(started_at=_iso(_now() + timedelta(minutes=30)), ended_at=_iso(_now() + timedelta(minutes=31))),
        lambda p: p.update(started_at=_iso(_now()), ended_at=_iso(_now() - timedelta(seconds=10))),
    ],
)
def test_invalid_event_rejected(client, tokens, student_course, student_chapters, mutate):
    payload = _event_payload(student_course["id"], student_chapters[1]["id"], 30)
    mutate(payload)
    response = client.post("/api/v1/learning/events", json=payload, headers=auth(tokens["student"]))
    assert response.status_code == 422


def test_cross_course_chapter_rejected(client, tokens, student_course, db_session):
    other_chapter = db_session.execute(
        text("SELECT id FROM chapters WHERE course_id != :c LIMIT 1"), {"c": student_course["id"]}
    ).scalar()
    payload = _event_payload(student_course["id"], other_chapter, 30)
    response = client.post("/api/v1/learning/events", json=payload, headers=auth(tokens["student"]))
    assert response.status_code == 400


def test_overlapping_time_range_not_double_counted(client, tokens, student_course, student_chapters, db_session):
    chapter_id = student_chapters[1]["id"]
    # 避开演示数据里已有的学习记录，保证本用例只验证自身的重叠逻辑。
    latest_end = db_session.execute(
        text(
            "SELECT MAX(ended_at) FROM learning_logs WHERE student_id="
            "(SELECT id FROM users WHERE username='student') AND ended_at IS NOT NULL"
        )
    ).scalar()
    db_session.rollback()
    ended = _now() - timedelta(hours=9)
    if latest_end:
        ended = max(ended, datetime.fromisoformat(str(latest_end).replace(" ", "T")) + timedelta(minutes=2))
    started = ended - timedelta(seconds=40)
    first = _event_payload(student_course["id"], chapter_id, 40, started=started, ended=ended)
    assert client.post("/api/v1/learning/events", json=first, headers=auth(tokens["student"])).status_code == 200
    # 与已记录时间段重叠 20 秒：只接受未重叠的 20 秒。
    overlapping = _event_payload(
        student_course["id"], chapter_id, 40,
        started=started + timedelta(seconds=20), ended=ended + timedelta(seconds=20),
    )
    response = client.post("/api/v1/learning/events", json=overlapping, headers=auth(tokens["student"]))
    assert response.status_code == 200
    assert response.json()["data"]["accepted_seconds"] == 20

    # 完全重叠的请求必须被拒绝。
    full_overlap = _event_payload(
        student_course["id"], chapter_id, 30,
        started=started + timedelta(seconds=2), ended=started + timedelta(seconds=32),
    )
    rejected = client.post("/api/v1/learning/events", json=full_overlap, headers=auth(tokens["student"]))
    assert rejected.status_code == 409


def test_concurrent_events_keep_sum_consistent(client, tokens, student_course, student_chapters, db_session):
    from concurrent.futures import ThreadPoolExecutor

    # 演示学生近 7 天已有大量学习记录，任何近期时间窗都可能与之重叠（重叠校验本身正确）。
    # 这里通过管理员接口新建一个没有任何学习历史的学生，专门验证并发一致性。
    username = "concurrency_probe_student"
    client.post("/api/v1/admin/users", headers=auth(tokens["admin"]), json={
        "username": username, "password": "Probe@12345", "real_name": "并发探针学生", "role": "student",
    })
    login = login_student = client.post("/api/v1/auth/login",
                                       json={"username": username, "password": "Probe@12345"})
    assert login_student.status_code == 200, login_student.text
    probe_token = login.json()["data"]["access_token"]
    enroll = client.post("/api/v1/courses/%d/enroll" % student_course["id"],
                         headers=auth(probe_token))
    assert enroll.status_code == 200, enroll.text

    chapter_id = student_chapters[1]["id"]
    payloads = []
    base = _now() - timedelta(minutes=10)
    for index in range(6):
        start = base + timedelta(seconds=index * 60)
        payloads.append(
            _event_payload(
                student_course["id"], chapter_id, 30,
                started=start, ended=start + timedelta(seconds=30),
            )
        )
    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(
            pool.map(
                lambda p: client.post("/api/v1/learning/events", json=p,
                                      headers=auth(probe_token)).status_code,
                payloads,
            )
        )
    assert responses.count(200) >= 1

    # 结束当前只读事务，读取最新已提交数据。
    db_session.rollback()
    progress_seconds = db_session.execute(
        text(
            "SELECT study_seconds FROM learning_progress WHERE chapter_id=:c AND student_id="
            "(SELECT id FROM users WHERE username=:u)"
        ),
        {"c": chapter_id, "u": username},
    ).scalar() or 0
    db_session.rollback()
    new_log_seconds = int(
        db_session.execute(
            text(
                "SELECT COALESCE(SUM(duration_seconds),0) FROM learning_logs WHERE event_id IN :ids"
            ).bindparams(bindparam("ids", expanding=True)),
            {"ids": [p["event_id"] for p in payloads]},
        ).scalar()
    )
    db_session.rollback()
    # 并发请求全部成功计时且没有丢失更新：进度累计 = 新增日志之和。
    assert progress_seconds == new_log_seconds
    assert responses.count(200) == 6


def test_complete_chapter_and_repeat(client, tokens, student_course, student_chapters):
    chapter_id = student_chapters[2]["id"]
    first = client.post("/api/v1/learning/chapters/%d/complete" % chapter_id, headers=auth(tokens["student"]))
    assert first.status_code == 200
    first_data = first.json()["data"]
    second = client.post("/api/v1/learning/chapters/%d/complete" % chapter_id, headers=auth(tokens["student"]))
    second_data = second.json()["data"]
    assert second_data["already_completed"] is True
    assert second_data["completed_chapters"] == first_data["completed_chapters"]


def test_finish_course_reaches_100_percent(client, tokens, db_session):
    course_id = db_session.execute(
        text(
            "SELECT e.course_id FROM enrollments e JOIN users u ON u.id=e.student_id "
            "WHERE u.username='student' AND e.status='active' ORDER BY e.id LIMIT 1"
        )
    ).scalar()
    detail = client.get("/api/v1/courses/%d" % course_id, headers=auth(tokens["student"])).json()["data"]
    last = None
    for chapter in detail["chapters"]:
        last = client.post(
            "/api/v1/learning/chapters/%d/complete" % chapter["id"], headers=auth(tokens["student"])
        ).json()["data"]
    assert last["progress_percent"] == 100
    assert last["is_course_completed"] is True

    dashboard = client.get("/api/v1/student/dashboard", headers=auth(tokens["student"])).json()["data"]
    course = next(item for item in dashboard["my_courses"] if item["course_id"] == course_id)
    assert course["progress_percent"] == 100


def test_archived_course_history_review(client, tokens, db_session):
    # 演示数据中不一定有归档课程；这里在独立测试库中自行构造：
    # 选一门学生已选的课程临时归档，验证已选学生仍可回顾内容，测试后恢复原状态。
    from app.models.course import Course, Enrollment
    from app.models.user import User

    student = db_session.query(User).filter(User.username == "student").one()
    enrollment = (
        db_session.query(Enrollment)
        .filter(Enrollment.student_id == student.id, Enrollment.status != "dropped")
        .first()
    )
    assert enrollment is not None, "演示学生应至少有一门已选课程"
    course = db_session.get(Course, enrollment.course_id)
    original_status = course.status
    course.status = "archived"
    db_session.commit()
    try:
        detail = client.get("/api/v1/courses/%d" % course.id, headers=auth(tokens["student"]))
        assert detail.status_code == 200
        assert detail.json()["data"]["id"] == course.id
        # 归档课程不接受新选课，但已选学生仍能回顾。
        listing = client.get("/api/v1/courses", params={"page_size": 24}, headers=auth(tokens["student"]))
        assert listing.status_code == 200
    finally:
        course.status = original_status
        db_session.commit()


# ---------------------------------------------------------------- 管理员
def test_admin_user_search_and_pagination(client, tokens):
    response = client.get(
        "/api/v1/admin/users", params={"page": 1, "page_size": 5, "keyword": "student"}, headers=auth(tokens["admin"])
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] >= 1
    assert len(data["items"]) <= 5
    assert all("student" in item["username"] or "student" in item["real_name"] for item in data["items"])
    assert all("password" not in item for item in data["items"])


@pytest.fixture(scope="module")
def temp_user(client, tokens):
    import time

    username = "e2e_user_%d" % int(time.time())
    response = client.post(
        "/api/v1/admin/users",
        json={
            "username": username,
            "password": "TempPass@123",
            "real_name": "端到端测试用户",
            "role": "student",
            "email": "%s@example.com" % username,
        },
        headers=auth(tokens["admin"]),
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_disable_user_blocks_login_and_old_token(client, tokens, temp_user):
    from conftest import login

    login_response = login(client, temp_user["username"], "TempPass@123")
    old_token = login_response.json()["data"]["access_token"]

    disable = client.patch(
        "/api/v1/admin/users/%d/status" % temp_user["id"],
        json={"status": "disabled"},
        headers=auth(tokens["admin"]),
    )
    assert disable.status_code == 200
    assert login(client, temp_user["username"], "TempPass@123").status_code == 403
    assert client.get("/api/v1/auth/me", headers=auth(old_token)).status_code == 403

    enable = client.patch(
        "/api/v1/admin/users/%d/status" % temp_user["id"],
        json={"status": "active"},
        headers=auth(tokens["admin"]),
    )
    assert enable.status_code == 200
    assert login(client, temp_user["username"], "TempPass@123").status_code == 200


def test_password_reset_invalidates_old_token(client, tokens, temp_user):
    from conftest import login

    old_token = login(client, temp_user["username"], "TempPass@123").json()["data"]["access_token"]
    reset = client.post(
        "/api/v1/admin/users/%d/reset-password" % temp_user["id"],
        json={"new_password": "NewPass@456"},
        headers=auth(tokens["admin"]),
    )
    assert reset.status_code == 200
    assert "password" not in reset.text.lower() or "password_hash" not in reset.text
    assert client.get("/api/v1/auth/me", headers=auth(old_token)).status_code == 401
    assert login(client, temp_user["username"], "TempPass@123").status_code == 401
    assert login(client, temp_user["username"], "NewPass@456").status_code == 200


def test_user_cannot_escalate_role(client, tokens, temp_user):
    from conftest import login

    student_token = login(client, temp_user["username"], "NewPass@456").json()["data"]["access_token"]
    response = client.patch(
        "/api/v1/admin/users/%d" % temp_user["id"],
        json={"role": "admin"},
        headers=auth(student_token),
    )
    assert response.status_code == 403


def test_admin_cannot_disable_self_or_last_admin(client, tokens):
    me = client.get("/api/v1/auth/me", headers=auth(tokens["admin"])).json()["data"]
    response = client.patch(
        "/api/v1/admin/users/%d/status" % me["id"], json={"status": "disabled"}, headers=auth(tokens["admin"])
    )
    assert response.status_code == 409


def test_category_crud_and_reference_guard(client, tokens):
    created = client.post(
        "/api/v1/admin/categories",
        json={"name": "自动化测试分类", "description": "临时分类", "sort_order": 99},
        headers=auth(tokens["admin"]),
    )
    assert created.status_code == 200
    category = created.json()["data"]

    updated = client.patch(
        "/api/v1/admin/categories/%d" % category["id"],
        json={"name": "自动化测试分类-改"},
        headers=auth(tokens["admin"]),
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["name"] == "自动化测试分类-改"

    deleted = client.delete("/api/v1/admin/categories/%d" % category["id"], headers=auth(tokens["admin"]))
    assert deleted.status_code == 200

    referenced = client.get("/api/v1/admin/categories", headers=auth(tokens["admin"])).json()["data"]
    with_courses = next(item for item in referenced if item["course_count"] > 0)
    blocked = client.delete("/api/v1/admin/categories/%d" % with_courses["id"], headers=auth(tokens["admin"]))
    assert blocked.status_code == 409


def test_non_admin_cannot_access_admin_api(client, tokens):
    for token in (tokens["student"], tokens["teacher"]):
        assert client.get("/api/v1/admin/users", headers=auth(token)).status_code == 403
