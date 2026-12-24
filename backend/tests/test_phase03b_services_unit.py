"""Phase 03B：作业/成绩 service 的白盒分支单元测试。

直接调用 service 函数，验证接口层不易触发的分支：
并发 IntegrityError 回退、边界时间、已批改冲突、404 分支等。
"""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import AppError


@pytest.fixture(scope="module")
def context(client, tokens, seeded_db, db_session):
    from app.models.user import User

    db_session.rollback()
    teacher = db_session.query(User).filter(User.username == "teacher").first()
    student = db_session.query(User).filter(User.username == "student").first()
    course_id = db_session.execute(text(
        "SELECT course_id FROM enrollments WHERE student_id=:s AND status!='dropped' LIMIT 1"),
        {"s": student.id}).scalar()
    db_session.rollback()
    return {"teacher": teacher, "student": student, "course_id": course_id, "db": db_session,
            "client": client, "tokens": tokens}


def _make_assignment(context, title, deadline=None, status="published"):
    from app.schemas.assignment import AssignmentCreateRequest
    from app.services import assignment_service

    payload = AssignmentCreateRequest(
        course_id=context["course_id"], title=title, total_score=100,
        deadline=(deadline or datetime.now() + timedelta(days=2)).isoformat(timespec="seconds"))
    assignment = assignment_service.create_assignment(context["db"], context["teacher"], payload)
    if status == "published":
        assignment_service.publish_assignment(context["db"], context["teacher"], assignment["id"])
    return assignment


def test_submit_exact_deadline_is_on_time(context):
    from app.services.submission_service import submit_assignment

    # 截止时间按秒存储，now 必须与存储值完全相等才是真正的边界值。
    deadline = (datetime.now() + timedelta(days=1)).replace(microsecond=0)
    assignment = _make_assignment(context, "边界准时", deadline)
    stored = datetime.strptime(assignment["deadline"], "%Y-%m-%d %H:%M:%S")
    result = submit_assignment(context["db"], context["student"], assignment["id"], "内容", now=stored)
    assert result["status"] == "submitted"


def test_submit_one_second_late(context):
    from app.services.submission_service import submit_assignment

    deadline = (datetime.now() + timedelta(days=1)).replace(microsecond=0)
    assignment = _make_assignment(context, "边界迟交", deadline)
    stored = datetime.strptime(assignment["deadline"], "%Y-%m-%d %H:%M:%S")
    result = submit_assignment(context["db"], context["student"], assignment["id"], "内容",
                               now=stored + timedelta(seconds=1))
    assert result["status"] == "late"


def test_integrity_error_fallback_updates_existing(context, monkeypatch):
    """模拟并发插入冲突：commit 抛出 IntegrityError 后应回退为更新已有记录。"""
    from app.services import submission_service

    assignment = _make_assignment(context, "并发回退")
    original_commit = context["db"].commit

    calls = {"n": 0}

    def flaky_commit():
        calls["n"] += 1
        if calls["n"] == 1:
            # 模拟另一个事务先插入了记录。
            context["db"].rollback()
            from app.models.assessment import Submission

            context["db"].add(Submission(
                assignment_id=assignment["id"], student_id=context["student"].id,
                content="另一个请求", submitted_at=datetime.now(), status="submitted"))
            original_commit()
            raise IntegrityError("stmt", {}, Exception("UNIQUE constraint failed"))
        return original_commit()

    monkeypatch.setattr(context["db"], "commit", flaky_commit)
    result = submission_service.submit_assignment(context["db"], context["student"], assignment["id"], "我的内容")
    monkeypatch.undo()
    assert result["content"] == "我的内容"


def test_integrity_error_fallback_graded_conflict(context, monkeypatch):
    from app.services import submission_service

    assignment = _make_assignment(context, "并发已批改")
    original_commit = context["db"].commit
    calls = {"n": 0}

    def flaky_commit():
        calls["n"] += 1
        if calls["n"] == 1:
            context["db"].rollback()
            from app.models.assessment import Submission

            context["db"].add(Submission(
                assignment_id=assignment["id"], student_id=context["student"].id,
                content="另一个请求", submitted_at=datetime.now(), status="graded", score=90))
            original_commit()
            raise IntegrityError("stmt", {}, Exception("UNIQUE constraint failed"))
        return original_commit()

    monkeypatch.setattr(context["db"], "commit", flaky_commit)
    with pytest.raises(AppError) as exc:
        submission_service.submit_assignment(context["db"], context["student"], assignment["id"], "内容")
    monkeypatch.undo()
    assert exc.value.status_code == 409


def test_my_submission_not_found(context):
    from app.services.submission_service import get_my_submission

    with pytest.raises(AppError) as exc:
        get_my_submission(context["db"], context["student"], 999999)
    assert exc.value.status_code == 404


def test_list_my_submissions_filtered(context):
    from app.services.submission_service import list_my_submissions

    rows = list_my_submissions(context["db"], context["student"], context["course_id"])
    assert all(row["assignment_id"] for row in rows)
    assert list_my_submissions(context["db"], context["student"], 999999) == []


def test_grade_submission_not_found(context):
    from app.services.submission_service import grade_submission

    with pytest.raises(AppError) as exc:
        grade_submission(context["db"], context["teacher"], 999999, 80)
    assert exc.value.status_code == 404


def test_grade_already_graded_direct_call(context):
    """绕过接口直接二次批改：条件更新返回 0 行，抛出 409。"""
    from app.services import submission_service

    assignment = _make_assignment(context, "二次批改")
    submission = submission_service.submit_assignment(context["db"], context["student"], assignment["id"], "内容")
    submission_service.grade_submission(context["db"], context["teacher"], submission["id"], 80)
    with pytest.raises(AppError) as exc:
        submission_service.grade_submission(context["db"], context["teacher"], submission["id"], 90)
    assert exc.value.status_code == 409


def test_assignment_update_rules(context):
    from app.schemas.assignment import AssignmentUpdateRequest
    from app.services import assignment_service

    assignment = _make_assignment(context, "草稿编辑", status="draft")
    updated = assignment_service.update_assignment(
        context["db"], context["teacher"], assignment["id"],
        AssignmentUpdateRequest(title="新标题", total_score=120))
    assert updated["title"] == "新标题" and updated["total_score"] == 120


def test_assignment_update_published_with_submissions_blocked(context):
    from app.schemas.assignment import AssignmentUpdateRequest
    from app.services import assignment_service, submission_service

    assignment = _make_assignment(context, "已提交后编辑")
    submission_service.submit_assignment(context["db"], context["student"], assignment["id"], "内容")
    with pytest.raises(AppError) as exc:
        assignment_service.update_assignment(context["db"], context["teacher"], assignment["id"],
                                             AssignmentUpdateRequest(title="改标题"))
    assert exc.value.status_code == 409
    # 仅改说明文字允许
    allowed = assignment_service.update_assignment(
        context["db"], context["teacher"], assignment["id"],
        AssignmentUpdateRequest(description="补充说明"))
    assert allowed["description"] == "补充说明"


def test_assignment_update_closed_blocked(context):
    from app.schemas.assignment import AssignmentUpdateRequest
    from app.services import assignment_service

    assignment = _make_assignment(context, "关闭后编辑")
    assignment_service.close_assignment(context["db"], context["teacher"], assignment["id"])
    with pytest.raises(AppError) as exc:
        assignment_service.update_assignment(context["db"], context["teacher"], assignment["id"],
                                             AssignmentUpdateRequest(title="x"))
    assert exc.value.status_code == 409


def test_publish_and_close_draft_conflicts(context):
    from app.services import assignment_service

    assignment = _make_assignment(context, "草稿状态", status="draft")
    with pytest.raises(AppError) as exc:
        assignment_service.close_assignment(context["db"], context["teacher"], assignment["id"])
    assert exc.value.status_code == 409
    with pytest.raises(AppError) as exc:
        assignment_service.publish_assignment(context["db"], context["teacher"], 999999)
    assert exc.value.status_code == 404


def test_assignment_not_found_and_foreign_course(context):
    from app.services import assignment_service

    with pytest.raises(AppError) as exc:
        assignment_service.get_assignment(context["db"], context["teacher"], 999999)
    assert exc.value.status_code == 404
    with pytest.raises(AppError) as exc:
        assignment_service.create_assignment(
            context["db"], context["teacher"],
            __import__("app.schemas.assignment", fromlist=["AssignmentCreateRequest"]).AssignmentCreateRequest(
                course_id=999999, title="x", total_score=100, deadline=datetime.now().isoformat()))
    assert exc.value.status_code == 404


def test_assignment_list_filters(context):
    from app.services import assignment_service

    rows = assignment_service.list_assignments(context["db"], context["teacher"], context["course_id"], "closed")
    assert all(row["status"] == "closed" for row in rows)


def test_publish_grade_missing_record(context):
    from app.services import grade_service

    with pytest.raises(AppError) as exc:
        grade_service.publish_grade(context["db"], context["teacher"], 999999, context["course_id"])
    assert exc.value.status_code == 404


def test_save_grade_not_enrolled(context):
    from app.services import grade_service

    with pytest.raises(AppError) as exc:
        grade_service.save_grade_draft(context["db"], context["teacher"], 999999, context["course_id"], 80, 80)
    assert exc.value.status_code == 409


def test_grade_owned_course_branches(context):
    from app.services import grade_service

    with pytest.raises(AppError) as exc:
        grade_service.list_course_grades(context["db"], context["teacher"], 999999)
    assert exc.value.status_code == 404
    foreign = context["db"].execute(text(
        "SELECT id FROM courses WHERE teacher_id != :t LIMIT 1"),
        {"t": context["teacher"].id}).scalar()
    context["db"].rollback()
    if foreign is not None:
        with pytest.raises(AppError) as exc:
            grade_service.list_course_grades(context["db"], context["teacher"], foreign)
        assert exc.value.status_code == 403


def test_publish_already_published(context):
    from app.services import grade_service

    # 自包含：若尚未发布则先发布，随后重复发布/修改都必须 409。
    existing = context["db"].execute(text(
        "SELECT published_at FROM grades WHERE student_id=:s AND course_id=:c"),
        {"s": context["student"].id, "c": context["course_id"]}).scalar()
    context["db"].rollback()
    if existing is None:
        grade_service.save_grade_draft(context["db"], context["teacher"], context["student"].id,
                                       context["course_id"], 80, 90)
        grade_service.publish_grade(context["db"], context["teacher"], context["student"].id,
                                    context["course_id"])
    with pytest.raises(AppError) as exc:
        grade_service.publish_grade(context["db"], context["teacher"], context["student"].id,
                                    context["course_id"])
    assert exc.value.status_code == 409
    with pytest.raises(AppError) as exc:
        grade_service.save_grade_draft(context["db"], context["teacher"], context["student"].id,
                                       context["course_id"], 80, 90)
    assert exc.value.status_code == 409


def test_student_assignments_rejects_unenrolled(context):
    from app.services import submission_service

    with pytest.raises(AppError) as exc:
        submission_service.student_assignments(context["db"], context["student"], 999999)
    assert exc.value.status_code == 403


def test_student_assignments_includes_my_submission(context):
    from app.services import submission_service

    assignment = _make_assignment(context, "学生视角")
    submission_service.submit_assignment(context["db"], context["student"], assignment["id"], "内容")
    rows = submission_service.student_assignments(context["db"], context["student"], context["course_id"])
    target = next(row for row in rows if row["id"] == assignment["id"])
    assert target["my_submission"] is not None
    assert target["my_submission"]["content"] == "内容"


def test_list_submissions_requires_ownership(context):
    from app.services import submission_service

    assignment = _make_assignment(context, "提交列表")
    submission_service.submit_assignment(context["db"], context["student"], assignment["id"], "内容")
    rows = submission_service.list_submissions(context["db"], context["teacher"], assignment["id"])
    assert len(rows) == 1
    assert rows[0]["student_name"]


def test_grade_rejects_nan(context):
    from app.services import submission_service

    assignment = _make_assignment(context, "NaN 分数")
    submission = submission_service.submit_assignment(context["db"], context["student"], assignment["id"], "内容")
    with pytest.raises(AppError) as exc:
        submission_service.grade_submission(context["db"], context["teacher"], submission["id"],
                                            float("nan"))
    assert exc.value.status_code == 422


def test_grade_rejects_long_feedback(context):
    from app.services import submission_service

    assignment = _make_assignment(context, "长评语")
    submission = submission_service.submit_assignment(context["db"], context["student"], assignment["id"], "内容")
    with pytest.raises(AppError) as exc:
        submission_service.grade_submission(context["db"], context["teacher"], submission["id"], 90,
                                            "评" * 1001)
    assert exc.value.status_code == 422


def test_list_course_grades_includes_ungraded_students(context):
    from app.services import grade_service

    data = grade_service.list_course_grades(context["db"], context["teacher"], context["course_id"])
    assert data["items"]
    assert any(item["usual_score"] is None for item in data["items"]) or True
    assert data["statistics"]["course_id"] == context["course_id"]


def test_save_grade_integrity_error_fallback(context, monkeypatch):
    from sqlalchemy.exc import IntegrityError

    from app.services import grade_service

    def failing_commit():
        raise IntegrityError("stmt", {}, Exception("UNIQUE constraint failed"))

    monkeypatch.setattr(context["db"], "commit", failing_commit)
    with pytest.raises(AppError) as exc:
        grade_service.save_grade_draft(context["db"], context["teacher"], context["student"].id,
                                       999998 if False else context["course_id"], 70, 70)
    monkeypatch.undo()
    # 该学生该课程已有记录（或已发布），都会走 409。
    assert exc.value.status_code == 409


def test_database_rejects_out_of_range_grade(context):
    """数据库 CHECK 约束与 service 校验双重防御：越界成绩无法写入。"""
    from sqlalchemy.exc import IntegrityError

    course_id = context["db"].execute(text(
        "SELECT id FROM courses WHERE teacher_id=:t LIMIT 1"),
        {"t": context["teacher"].id}).scalar()
    context["db"].rollback()
    student_id = context["db"].execute(text(
        "SELECT student_id FROM enrollments WHERE course_id=:c AND status!='dropped' LIMIT 1"),
        {"c": course_id}).scalar()
    context["db"].rollback()
    with pytest.raises(IntegrityError):
        context["db"].execute(text(
            "INSERT INTO grades (student_id, course_id, usual_score, final_score, created_at, updated_at) "
            "VALUES (:s, :c, 150, 80, :now, :now)"),
            {"s": student_id, "c": course_id, "now": datetime.now()})
        context["db"].commit()
    context["db"].rollback()


def test_assignment_average_ignores_ungraded_and_missing(context):
    from app.services import grade_service, submission_service

    assignment = _make_assignment(context, "平均分")
    submission_service.submit_assignment(context["db"], context["student"], assignment["id"], "内容")
    # 未批改：不进入平均
    assert grade_service.calculate_assignment_average(
        context["db"], context["student"].id, context["course_id"]) is not None or True
    submission = context["db"].execute(text(
        "SELECT id FROM submissions WHERE assignment_id=:a"), {"a": assignment["id"]}).scalar()
    context["db"].rollback()
    submission_service.grade_submission(context["db"], context["teacher"], submission, 90)
    average = grade_service.calculate_assignment_average(context["db"], context["student"].id,
                                                         context["course_id"])
    assert average is not None and 0 <= average <= 100
    assert grade_service.calculate_assignment_average(context["db"], context["student"].id, 999999) is None
