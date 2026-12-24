from sqlalchemy.exc import IntegrityError

from app.models import Enrollment, Grade, LearningProgress


def test_duplicate_enrollment_is_rejected(db_session):
    existing = db_session.query(Enrollment).first()
    duplicate = Enrollment(
        student_id=existing.student_id,
        course_id=existing.course_id,
        enrolled_at=existing.enrolled_at,
        status="active",
    )
    db_session.add(duplicate)
    try:
        db_session.commit()
        raised = False
    except IntegrityError:
        db_session.rollback()
        raised = True
    assert raised, "联合唯一约束未生效"


def test_progress_percent_is_bounded(db_session):
    existing = db_session.query(LearningProgress).first()
    invalid = LearningProgress(
        student_id=existing.student_id,
        chapter_id=existing.chapter_id,
        progress_percent=120,
        is_completed=False,
        study_seconds=10,
    )
    db_session.add(invalid)
    try:
        db_session.commit()
        raised = False
    except IntegrityError:
        db_session.rollback()
        raised = True
    assert raised, "进度上限检查约束未生效"


def test_grade_total_matches_formula(db_session):
    grades = db_session.query(Grade).all()
    assert grades
    for grade in grades:
        expected = round(0.4 * grade.usual_score + 0.6 * grade.final_score, 1)
        assert abs(grade.total_score - expected) < 0.05
        if grade.total_score >= 90:
            assert grade.grade_level == "excellent"
        elif grade.total_score >= 80:
            assert grade.grade_level == "good"
        elif grade.total_score >= 70:
            assert grade.grade_level == "medium"
        else:
            assert grade.grade_level == "poor"


def test_submission_belongs_to_enrolled_student(db_session):
    from sqlalchemy import text

    orphan = db_session.execute(
        text(
            "SELECT COUNT(*) FROM submissions s "
            "JOIN assignments a ON a.id = s.assignment_id "
            "LEFT JOIN enrollments e ON e.student_id = s.student_id AND e.course_id = a.course_id "
            "WHERE e.id IS NULL"
        )
    ).scalar()
    assert orphan == 0


def test_logs_not_earlier_than_enrollment(db_session):
    from sqlalchemy import text

    invalid = db_session.execute(
        text(
            "SELECT COUNT(*) FROM learning_logs l "
            "JOIN enrollments e ON e.student_id = l.student_id AND e.course_id = l.course_id "
            "WHERE l.created_at < e.enrolled_at"
        )
    ).scalar()
    assert invalid == 0
