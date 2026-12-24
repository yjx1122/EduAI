"""Phase 03C 任务 9（12.1/12.2）：真实业务联动与学习行为动态变化测试。

在业务数据库的**临时副本**上执行真实业务操作（选课 -> 学习 -> 完成章节 -> 提交作业
-> 教师批改 -> 继续学习 -> 再次预测），每一步记录六维特征与预测变化；
最后修改正式成绩，验证特征与预测不变（不存在标签泄漏）。

不修改演示数据库。输出：ml/results/phase03c/business_dynamics.json
"""

import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from ml.config import PROJECT_ROOT, RESULTS_DIR

OUT_DIR = RESULTS_DIR / "phase03c"
SNAPSHOT_DB = OUT_DIR / "snapshot" / "eduai_phase03c_snapshot.db"
FEATURES = ["total_effective_minutes", "recent_7d_minutes", "completed_chapter_ratio",
            "active_days_14d", "assignment_submission_rate", "graded_assignment_mean_score"]


def main() -> None:
    temp_dir = Path(tempfile.mkdtemp(prefix="phase03c_", dir=OUT_DIR))
    temp_db = temp_dir / "dynamics.db"
    try:
        _run(temp_db)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _run(temp_db: Path) -> None:
    shutil.copy2(SNAPSHOT_DB, temp_db)
    os.environ["DATABASE_URL"] = "sqlite:///" + temp_db.as_posix()
    sys.path.insert(0, str(PROJECT_ROOT / "backend"))

    from app.core.database import SessionLocal
    from app.models.assessment import Assignment, Grade, Submission
    from app.models.course import Chapter, Course, Enrollment
    from app.models.learning import LearningLog, LearningProgress
    from app.models.user import User
    from app.services.prediction_service import _build_features, predict_course_score

    db = SessionLocal()
    timeline = []
    try:
        student = db.query(User).filter(User.role == "student").order_by(User.id).first()
        # 选一门学生没有正式成绩、也没有选课的课程。
        enrolled = {row[0] for row in db.query(Enrollment.course_id).filter(Enrollment.student_id == student.id)}
        graded = {row[0] for row in db.query(Grade.course_id).filter(Grade.student_id == student.id)}
        course = next(c for c in db.query(Course).filter(Course.status == "published").order_by(Course.id)
                      if c.id not in enrolled and c.id not in graded)
        chapters = db.query(Chapter).filter(Chapter.course_id == course.id).order_by(Chapter.id).all()
        student_id, course_id, course_title = int(student.id), int(course.id), course.title

        def record(step):
            db.flush()
            built = _build_features(db, student, course)
            try:
                prediction = predict_course_score(db, student, course.id)
            except Exception as error:  # 未选课时业务入口按设计拒绝（403）
                prediction = {"level": None, "level_label": None, "probabilities": None,
                              "confidence": None, "advice": [], "model_version": None,
                              "degraded": True, "reason": "not_enrolled: %s" % error}
            timeline.append({
                "step": step,
                "features": built["features"],
                "level": prediction["level"], "level_label": prediction["level_label"],
                "probabilities": prediction["probabilities"],
                "confidence": prediction["confidence"],
                "advice": prediction["advice"], "model_version": prediction["model_version"],
                "degraded": prediction["degraded"], "reason": prediction["reason"],
            })

        record("0_initial_not_enrolled")
        db.add(Enrollment(student_id=student.id, course_id=course.id, status="active",
                          enrolled_at=datetime.now()))
        record("1_enrolled")

        now = datetime.now()
        for day_offset in range(12):
            db.add(LearningLog(student_id=student.id, course_id=course.id, chapter_id=chapters[0].id,
                               action_type="study", duration_seconds=1800,
                               created_at=now - timedelta(days=11 - day_offset),
                               started_at=now - timedelta(days=11 - day_offset),
                               ended_at=now - timedelta(days=11 - day_offset) + timedelta(minutes=30)))
        record("2_learning_minutes")

        for chapter in chapters[:3]:
            db.add(LearningProgress(student_id=student.id, chapter_id=chapter.id, progress_percent=100,
                                   is_completed=True, study_seconds=3600, completed_at=now,
                                   last_studied_at=now, created_at=now, updated_at=now))
        record("3_chapters_completed")

        assignment = db.query(Assignment).filter(Assignment.course_id == course.id).first()
        submission = None
        if assignment is not None:
            submission = Submission(assignment_id=assignment.id, student_id=student.id, content="answer",
                                    status="submitted", submitted_at=now)
            db.add(submission)
            record("4_assignment_submitted")
            submission.status = "graded"
            submission.score = 85
            submission.graded_at = now + timedelta(hours=2)
            record("5_assignment_graded")

        for day_offset in range(3):
            db.add(LearningLog(student_id=student.id, course_id=course.id, chapter_id=chapters[3].id,
                               action_type="study", duration_seconds=2400,
                               created_at=now - timedelta(days=2 - day_offset),
                               started_at=now - timedelta(days=2 - day_offset),
                               ended_at=now - timedelta(days=2 - day_offset) + timedelta(minutes=40)))
        record("6_continue_learning")

        # 修改正式成绩：同一时间截点下特征与预测必须不变。
        grade = Grade(student_id=student.id, course_id=course.id, usual_score=99, final_score=99,
                      total_score=99, grade_level="excellent", published_at=now,
                      created_at=now, updated_at=now)
        db.add(grade)
        before = timeline[-1]
        record("7_official_grade_published")
        after = timeline[-1]
        grade_check = {
            "features_unchanged": before["features"] == after["features"],
            "prediction_blocked_by_grade": after["reason"] == "official_grade_published",
            "model_input_unchanged": before["features"] == after["features"],
        }
    finally:
        db.rollback()
        db.close()

    payload = {"student_id": student_id, "course_id": course_id, "course_title": course_title,
               "timeline": timeline, "grade_isolation": grade_check,
               "note": "在业务库临时副本上执行；演示数据库未被修改。"}
    (OUT_DIR / "business_dynamics.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                                    encoding="utf-8")
    for row in timeline:
        print(row["step"], row["level_label"], row["confidence"], row["degraded"],
              {k: row["features"][k] for k in ("total_effective_minutes", "completed_chapter_ratio",
                                               "assignment_submission_rate")})
    print("grade isolation:", grade_check)


if __name__ == "__main__":
    main()
