"""Phase 03B：M7 作业管理与提交/批改测试（独立测试数据库）。

覆盖：教师作业生命周期、学生提交规则（空内容、长度、迟交、关闭、已批改、重复、并发）、
批改权限与分数校验。
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from conftest import auth


@pytest.fixture(scope="module")
def teacher_course(client, tokens, seeded_db, db_session):
    course_id = db_session.execute(text(
        "SELECT id FROM courses WHERE teacher_id=(SELECT id FROM users WHERE username='teacher') "
        "AND status='published' LIMIT 1")).scalar()
    db_session.rollback()
    if course_id is None:
        course_id = client.post("/api/v1/teacher/courses", headers=auth(tokens["teacher"]), json={
            "title": "作业测试课程", "category_id": 1, "difficulty": "beginner"}).json()["data"]["id"]
        client.post("/api/v1/teacher/courses/%d/chapters" % course_id, headers=auth(tokens["teacher"]),
                    json={"title": "第一章", "content": "内容", "estimated_minutes": 10})
        client.post("/api/v1/teacher/courses/%d/publish" % course_id, headers=auth(tokens["teacher"]))
    return course_id


@pytest.fixture(scope="module")
def enrolled_student(client, tokens, teacher_course):
    client.post("/api/v1/courses/%d/enroll" % teacher_course, headers=auth(tokens["student"]))
    return tokens["student"]


def create_assignment(client, tokens, course_id, title="作业一", deadline=None, status="draft"):
    deadline = deadline or (datetime.now() + timedelta(days=3)).isoformat(timespec="seconds")
    response = client.post("/api/v1/teacher/assignments", headers=auth(tokens["teacher"]),
                           json={"course_id": course_id, "title": title, "description": "说明",
                                 "total_score": 100, "deadline": deadline})
    assert response.status_code == 200, response.text
    assignment = response.json()["data"]
    if status == "published":
        published = client.post("/api/v1/teacher/assignments/%d/publish" % assignment["id"],
                                headers=auth(tokens["teacher"]))
        assert published.status_code == 200, published.text
        assignment = published.json()["data"]
    return assignment


# ---------------------------------------------------------------- 教师作业管理
def test_teacher_creates_assignment(client, tokens, teacher_course):
    assignment = create_assignment(client, tokens, teacher_course, "创建作业")
    assert assignment["status"] == "draft"
    assert assignment["course_id"] == teacher_course


def test_teacher_cannot_manage_other_teacher_course(client, tokens, teacher_course, seeded_db, db_session):
    """在独立测试库中构造属于另一名教师的课程，验证越权创建作业被拒绝。"""
    from app.models.course import Course
    from app.models.user import User

    teacher = db_session.query(User).filter(User.username == "teacher").first()
    other = db_session.query(User).filter(User.role == "teacher", User.id != teacher.id).first()
    if other is None:
        other = User(username="other_teacher", password_hash=teacher.password_hash,
                     real_name="其他教师", role="teacher")
        db_session.add(other)
        db_session.flush()
    other_course = Course(category_id=1, teacher_id=other.id, title="其他教师课程",
                          difficulty="beginner", status="published")
    db_session.add(other_course)
    db_session.flush()
    other_course_id = other_course.id
    db_session.commit()
    try:
        response = client.post("/api/v1/teacher/assignments", headers=auth(tokens["teacher"]),
                               json={"course_id": other_course_id, "title": "越权作业", "total_score": 100,
                                     "deadline": (datetime.now() + timedelta(days=1)).isoformat()})
        assert response.status_code == 403
    finally:
        db_session.delete(other_course)
        db_session.commit()


def test_non_teacher_cannot_create_assignment(client, tokens, teacher_course):
    response = client.post("/api/v1/teacher/assignments", headers=auth(tokens["student"]),
                           json={"course_id": teacher_course, "title": "学生创建", "total_score": 100,
                                 "deadline": (datetime.now() + timedelta(days=1)).isoformat()})
    assert response.status_code == 403


def test_invalid_deadline_rejected(client, tokens, teacher_course):
    response = client.post("/api/v1/teacher/assignments", headers=auth(tokens["teacher"]),
                           json={"course_id": teacher_course, "title": "坏时间", "total_score": 100,
                                 "deadline": "not-a-date"})
    assert response.status_code == 422


def test_publish_and_close_lifecycle(client, tokens, teacher_course):
    assignment = create_assignment(client, tokens, teacher_course, "生命周期")
    published = client.post("/api/v1/teacher/assignments/%d/publish" % assignment["id"],
                            headers=auth(tokens["teacher"]))
    assert published.json()["data"]["status"] == "published"
    again = client.post("/api/v1/teacher/assignments/%d/publish" % assignment["id"],
                        headers=auth(tokens["teacher"]))
    assert again.status_code == 409
    closed = client.post("/api/v1/teacher/assignments/%d/close" % assignment["id"],
                         headers=auth(tokens["teacher"]))
    assert closed.json()["data"]["status"] == "closed"
    reopen = client.post("/api/v1/teacher/assignments/%d/publish" % assignment["id"],
                         headers=auth(tokens["teacher"]))
    assert reopen.status_code == 409


def test_statistics(client, tokens, teacher_course, enrolled_student):
    assignment = create_assignment(client, tokens, teacher_course, "统计", status="published")
    stats = client.get("/api/v1/teacher/assignments/%d/statistics" % assignment["id"],
                       headers=auth(tokens["teacher"])).json()["data"]
    assert stats["enrolled_count"] >= 1
    assert stats["submitted_count"] == 0
    assert stats["average_score"] is None


# ---------------------------------------------------------------- 学生提交
def test_student_sees_published_assignment(client, tokens, teacher_course, enrolled_student):
    create_assignment(client, tokens, teacher_course, "可见作业", status="published")
    listing = client.get("/api/v1/student/courses/%d/assignments" % teacher_course,
                         headers=auth(enrolled_student))
    assert listing.status_code == 200
    assert any(item["title"] == "可见作业" for item in listing.json()["data"])


def test_assignment_not_found(client, tokens, enrolled_student):
    response = client.post("/api/v1/student/assignments/999999/submissions",
                           headers=auth(enrolled_student), json={"content": "x"})
    assert response.status_code == 404


def test_unenrolled_student_cannot_submit(client, tokens, teacher_course):
    """新建一个未选课的学生，对已发布作业提交必须被 403 拒绝。"""
    assignment = create_assignment(client, tokens, teacher_course, "未选课提交", status="published")
    client.post("/api/v1/admin/users", headers=auth(tokens["admin"]), json={
        "username": "unenrolled_probe", "password": "Probe@12345", "real_name": "未选课学生",
        "role": "student"})
    login = client.post("/api/v1/auth/login",
                        json={"username": "unenrolled_probe", "password": "Probe@12345"})
    probe_token = login.json()["data"]["access_token"]
    response = client.post("/api/v1/student/assignments/%d/submissions" % assignment["id"],
                           headers=auth(probe_token), json={"content": "x"})
    assert response.status_code == 403


def test_draft_assignment_not_submittable(client, tokens, teacher_course, enrolled_student):
    assignment = create_assignment(client, tokens, teacher_course, "草稿作业")
    response = client.post("/api/v1/student/assignments/%d/submissions" % assignment["id"],
                           headers=auth(enrolled_student), json={"content": "内容"})
    assert response.status_code == 409


@pytest.mark.parametrize("content", ["", "   ", "\n\t "])
def test_empty_content_rejected(client, tokens, teacher_course, enrolled_student, content):
    assignment = create_assignment(client, tokens, teacher_course, "空内容", status="published")
    response = client.post("/api/v1/student/assignments/%d/submissions" % assignment["id"],
                           headers=auth(enrolled_student), json={"content": content})
    assert response.status_code == 422


@pytest.mark.parametrize("length,expected", [(1, 200), (4999, 200), (5000, 200), (5001, 422)])
def test_content_length_boundary(client, tokens, teacher_course, enrolled_student, length, expected):
    assignment = create_assignment(client, tokens, teacher_course, "长度%d" % length, status="published")
    response = client.post("/api/v1/student/assignments/%d/submissions" % assignment["id"],
                           headers=auth(enrolled_student), json={"content": "a" * length})
    assert response.status_code == expected


def test_late_submission_marked(client, tokens, teacher_course, enrolled_student):
    deadline = (datetime.now() - timedelta(minutes=5)).isoformat(timespec="seconds")
    assignment = create_assignment(client, tokens, teacher_course, "迟交", deadline=deadline,
                                   status="published")
    response = client.post("/api/v1/student/assignments/%d/submissions" % assignment["id"],
                           headers=auth(enrolled_student), json={"content": "迟交内容"})
    assert response.status_code == 200
    assert response.json()["data"]["status"] == "late"
    assert response.json()["data"]["is_late"] is True


def test_exact_deadline_is_on_time(client, tokens, teacher_course, enrolled_student):
    """边界：now == deadline 视为准时（由纯判断函数 _is_late 验证）。"""
    from app.services.submission_service import _is_late

    moment = datetime(2026, 1, 1, 12, 0, 0)
    assert _is_late(moment, moment) is False
    assert _is_late(moment + timedelta(seconds=1), moment) is True
    assert _is_late(moment - timedelta(seconds=1), moment) is False


def test_closed_assignment_rejects_submission(client, tokens, teacher_course, enrolled_student):
    assignment = create_assignment(client, tokens, teacher_course, "已关闭", status="published")
    client.post("/api/v1/teacher/assignments/%d/close" % assignment["id"], headers=auth(tokens["teacher"]))
    response = client.post("/api/v1/student/assignments/%d/submissions" % assignment["id"],
                           headers=auth(enrolled_student), json={"content": "关闭后提交"})
    assert response.status_code == 409


def test_resubmit_before_grading_updates_record(client, tokens, teacher_course, enrolled_student, db_session):
    assignment = create_assignment(client, tokens, teacher_course, "重交", status="published")
    client.post("/api/v1/student/assignments/%d/submissions" % assignment["id"],
                headers=auth(enrolled_student), json={"content": "第一版"})
    second = client.post("/api/v1/student/assignments/%d/submissions" % assignment["id"],
                         headers=auth(enrolled_student), json={"content": "第二版"})
    assert second.status_code == 200
    assert second.json()["data"]["content"] == "第二版"
    count = db_session.execute(text(
        "SELECT COUNT(*) FROM submissions WHERE assignment_id=:a AND student_id="
        "(SELECT id FROM users WHERE username='student')"), {"a": assignment["id"]}).scalar()
    db_session.rollback()
    assert count == 1


def test_resubmit_after_grading_rejected(client, tokens, teacher_course, enrolled_student):
    assignment = create_assignment(client, tokens, teacher_course, "已批改", status="published")
    submission = client.post("/api/v1/student/assignments/%d/submissions" % assignment["id"],
                             headers=auth(enrolled_student), json={"content": "内容"}).json()["data"]
    client.post("/api/v1/teacher/submissions/%d/grade" % submission["id"],
                headers=auth(tokens["teacher"]), json={"score": 88, "feedback": "不错"})
    response = client.post("/api/v1/student/assignments/%d/submissions" % assignment["id"],
                           headers=auth(enrolled_student), json={"content": "改一下"})
    assert response.status_code == 409


def test_concurrent_first_submissions_keep_single_record(client, tokens, teacher_course, enrolled_student, db_session):
    assignment = create_assignment(client, tokens, teacher_course, "并发", status="published")
    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(
            lambda i: client.post("/api/v1/student/assignments/%d/submissions" % assignment["id"],
                                  headers=auth(enrolled_student), json={"content": "并发 %d" % i}).status_code,
            range(6)))
    assert statuses.count(200) >= 1
    count = db_session.execute(text(
        "SELECT COUNT(*) FROM submissions WHERE assignment_id=:a AND student_id="
        "(SELECT id FROM users WHERE username='student')"), {"a": assignment["id"]}).scalar()
    db_session.rollback()
    assert count == 1


# ---------------------------------------------------------------- 批改
def test_grade_permissions_and_scores(client, tokens, teacher_course, enrolled_student):
    assignment = create_assignment(client, tokens, teacher_course, "批改", status="published")
    submission = client.post("/api/v1/student/assignments/%d/submissions" % assignment["id"],
                             headers=auth(enrolled_student), json={"content": "答案"}).json()["data"]
    # 学生无权批改
    assert client.post("/api/v1/teacher/submissions/%d/grade" % submission["id"],
                       headers=auth(enrolled_student), json={"score": 10}).status_code == 403
    # 超出满分
    assert client.post("/api/v1/teacher/submissions/%d/grade" % submission["id"],
                       headers=auth(tokens["teacher"]), json={"score": 101}).status_code == 422
    # 负分
    assert client.post("/api/v1/teacher/submissions/%d/grade" % submission["id"],
                       headers=auth(tokens["teacher"]), json={"score": -1}).status_code == 422
    # 合法批改
    graded = client.post("/api/v1/teacher/submissions/%d/grade" % submission["id"],
                         headers=auth(tokens["teacher"]), json={"score": 92.5, "feedback": "很好"})
    assert graded.status_code == 200
    assert graded.json()["data"]["status"] == "graded"
    # 重复批改被拒绝
    assert client.post("/api/v1/teacher/submissions/%d/grade" % submission["id"],
                       headers=auth(tokens["teacher"]), json={"score": 60}).status_code == 409


def test_student_can_only_see_own_submission(client, tokens, teacher_course, enrolled_student, db_session):
    assignment = create_assignment(client, tokens, teacher_course, "隐私", status="published")
    other_submission = db_session.execute(text("SELECT id, assignment_id FROM submissions LIMIT 1")).first()
    db_session.rollback()
    if other_submission:
        listing = client.get("/api/v1/student/submissions", headers=auth(enrolled_student)).json()["data"]
        student_id = db_session.execute(text("SELECT id FROM users WHERE username='student'")).scalar()
        db_session.rollback()
        assert all(item["student_id"] == student_id for item in listing)
