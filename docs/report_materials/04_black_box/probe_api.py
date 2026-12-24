# -*- coding: utf-8 -*-
"""成绩预测接口 GET /api/v1/predictions/score 的黑盒探针。

在独立测试数据库（data/report_blackbox.db）上真实运行：
- 用 scripts/seed_data.py 播种演示数据；
- 用 fastapi.testclient.TestClient 发送真实 HTTP 请求；
- 逐条记录状态码、reason、level、confidence 等实际响应，写入 probe_results.json。

不修改业务数据库，不修改任何源码。
用法：在项目根目录执行  python docs/report_materials/04_black_box/probe_api.py
"""

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[3]
DB = PROJECT / "data" / "report_blackbox.db"
os.environ["DATABASE_URL"] = "sqlite:///" + str(DB).replace("\\", "/")
os.environ["JWT_SECRET"] = "blackbox-probe-secret-not-for-production"
sys.path.insert(0, str(PROJECT / "backend"))
sys.path.insert(0, str(PROJECT / "scripts"))

RESULTS = []


def record(case_id, purpose, equivalence, request_desc, status, body):
    data = (body or {}).get("data") if isinstance(body, dict) else None
    RESULTS.append({
        "case_id": case_id,
        "purpose": purpose,
        "equivalence": equivalence,
        "request": request_desc,
        "http_status": status,
        "code": (body or {}).get("code"),
        "message": (body or {}).get("message"),
        "reason": data.get("reason") if isinstance(data, dict) else None,
        "level": data.get("level") if isinstance(data, dict) else None,
        "level_label": data.get("level_label") if isinstance(data, dict) else None,
        "confidence": data.get("confidence") if isinstance(data, dict) else None,
        "advice": data.get("advice") if isinstance(data, dict) else None,
    })
    print("%-6s HTTP %-3s reason=%-24s level=%s" % (
        case_id, status, RESULTS[-1]["reason"], RESULTS[-1]["level"]))


def main():
    if DB.exists():
        DB.unlink()
    import seed_data

    seed_data.seed_demo_data(force=True)

    from fastapi.testclient import TestClient
    from sqlalchemy import text

    from app.core.database import SessionLocal
    from app.main import app

    db = SessionLocal()
    student_id = db.execute(text("SELECT id FROM users WHERE username='student'")).scalar()
    enrolled = [r[0] for r in db.execute(text(
        "SELECT course_id FROM enrollments WHERE student_id=:s AND status!='dropped'"),
        {"s": student_id})]
    published_grade_course = db.execute(text(
        "SELECT course_id FROM grades WHERE student_id=:s AND published_at IS NOT NULL LIMIT 1"),
        {"s": student_id}).scalar()
    not_enrolled = db.execute(text(
        "SELECT id FROM courses WHERE status='published' AND id NOT IN "
        "(SELECT course_id FROM enrollments WHERE student_id=:s) LIMIT 1"), {"s": student_id}).scalar()
    rich_course = db.execute(text(
        "SELECT e.course_id FROM enrollments e WHERE e.student_id=:s AND e.status!='dropped' "
        "AND e.course_id NOT IN (SELECT course_id FROM grades WHERE published_at IS NOT NULL) "
        "AND (SELECT COUNT(*) FROM learning_logs l WHERE l.student_id=e.student_id "
        "AND l.course_id=e.course_id) >= 10 LIMIT 1"), {"s": student_id}).scalar()
    db.rollback()
    db.close()

    with TestClient(app) as client:
        def login(username, password=seed_data.DEMO_PASSWORD):
            response = client.post("/api/v1/auth/login",
                                   json={"username": username, "password": password})
            return response.json()["data"]["access_token"]

        student = login("student")
        teacher = login("teacher")
        admin = login("admin")
        s_auth = {"Authorization": "Bearer %s" % student}
        t_auth = {"Authorization": "Bearer %s" % teacher}
        a_auth = {"Authorization": "Bearer %s" % admin}

        # ---- 等价类：合法输入
        r = client.get("/api/v1/predictions/score", params={"course_id": rich_course}, headers=s_auth)
        record("BB-01", "合法学生 + 合法课程 + 学习记录充足", "EC1,EC6",
               "GET course_id=%d（学生）" % rich_course, r.status_code, r.json())

        # ---- 无效等价类：未登录
        r = client.get("/api/v1/predictions/score", params={"course_id": 1})
        record("BB-02", "未登录用户", "EC9", "GET 无 Authorization", r.status_code, r.json())

        # ---- 无效等价类：角色错误
        for name, headers in (("教师", t_auth), ("管理员", a_auth)):
            r = client.get("/api/v1/predictions/score", params={"course_id": 1}, headers=headers)
            record("BB-03", "%s越权访问（非学生角色）" % name, "EC10",
                   "GET course_id=1（%s）" % name, r.status_code, r.json())

        # ---- 无效等价类：不存在的课程
        r = client.get("/api/v1/predictions/score", params={"course_id": 999999}, headers=s_auth)
        record("BB-04", "不存在的课程", "EC11", "GET course_id=999999", r.status_code, r.json())

        # ---- 无效等价类：未选修课程
        if not_enrolled:
            r = client.get("/api/v1/predictions/score", params={"course_id": not_enrolled}, headers=s_auth)
            record("BB-05", "未选修该课程", "EC12", "GET course_id=%d" % not_enrolled,
                   r.status_code, r.json())

        # ---- 无效等价类：已发布正式成绩
        if published_grade_course:
            r = client.get("/api/v1/predictions/score", params={"course_id": published_grade_course},
                           headers=s_auth)
            record("BB-06", "该课程已发布正式成绩", "EC13",
                   "GET course_id=%d" % published_grade_course, r.status_code, r.json())

        # ---- 无效等价类：非法参数格式
        for params, label in (({"course_id": "abc"}, "非整数"),
                              ({"course_id": 0}, "0（小于下限）"),
                              ({"course_id": -5}, "负数"),
                              ({}, "缺少必填参数")):
            r = client.get("/api/v1/predictions/score", params=params, headers=s_auth)
            record("BB-07", "非法参数：%s" % label, "EC14", "GET %s" % (params or "无参数"),
                   r.status_code, r.json())

        # ---- 无效等价类：新选课且没有学习记录
        from app.models.course import Chapter, Course, Enrollment
        from app.models.user import User

        db = SessionLocal()
        student_row = db.get(User, student_id)
        fresh = Course(category_id=1, teacher_id=student_id, title="黑盒测试新课程",
                       difficulty="beginner", status="published", created_at=datetime.now())
        db.add(fresh)
        db.flush()
        db.add(Chapter(course_id=fresh.id, title="第一章", sort_order=1, estimated_minutes=10))
        db.add(Enrollment(student_id=student_id, course_id=fresh.id, status="active"))
        db.commit()
        fresh_id = fresh.id
        db.close()
        r = client.get("/api/v1/predictions/score", params={"course_id": fresh_id}, headers=s_auth)
        record("BB-08", "刚刚选课且没有学习记录", "EC15", "GET course_id=%d" % fresh_id,
               r.status_code, r.json())

        # ---- 边界：已选课程的实际预测（边界观察：行为数/完成率）
        if enrolled:
            r = client.get("/api/v1/predictions/score", params={"course_id": enrolled[0]}, headers=s_auth)
            record("BB-09", "已选课程的实际预测（边界观察：行为数/完成率）", "EC6/EC7",
                   "GET course_id=%d" % enrolled[0], r.status_code, r.json())

        # ---- 边界：恰好 9 条与 10 条学习行为（MIN_BEHAVIOR_EVENTS = 10，“且”关系）
        from app.models.course import Chapter as ChapterModel
        from app.models.learning import LearningLog, LearningProgress

        for count, case_id in ((9, "BB-10"), (10, "BB-11")):
            db = SessionLocal()
            boundary = Course(category_id=1, teacher_id=student_id, title="边界课程%d" % count,
                              difficulty="beginner", status="published", created_at=datetime.now())
            db.add(boundary)
            db.flush()
            chapter = ChapterModel(course_id=boundary.id, title="第一章", sort_order=1,
                                   estimated_minutes=10)
            db.add(chapter)
            db.flush()
            db.add(Enrollment(student_id=student_id, course_id=boundary.id, status="active"))
            db.add(LearningProgress(student_id=student_id, chapter_id=chapter.id,
                                    progress_percent=100, is_completed=True,
                                    completed_at=datetime.now()))
            for i in range(count):
                db.add(LearningLog(student_id=student_id, course_id=boundary.id,
                                   chapter_id=chapter.id, action_type="study",
                                   duration_seconds=300,
                                   created_at=datetime.now() - timedelta(days=i % 5)))
            db.commit()
            boundary_id = boundary.id
            db.close()
            r = client.get("/api/v1/predictions/score", params={"course_id": boundary_id}, headers=s_auth)
            record(case_id, "边界：恰好 %d 条有效学习行为且已完成 1 章" % count, "EC6/EC7",
                   "GET course_id=%d" % boundary_id, r.status_code, r.json())

        # ---- 边界：行为数充足但章节完成率为 0
        db = SessionLocal()
        zero = Course(category_id=1, teacher_id=student_id, title="零完成率课程",
                      difficulty="beginner", status="published", created_at=datetime.now())
        db.add(zero)
        db.flush()
        chapter = ChapterModel(course_id=zero.id, title="第一章", sort_order=1, estimated_minutes=10)
        db.add(chapter)
        db.flush()
        db.add(Enrollment(student_id=student_id, course_id=zero.id, status="active"))
        for i in range(12):
            db.add(LearningLog(student_id=student_id, course_id=zero.id, chapter_id=chapter.id,
                               action_type="study", duration_seconds=300,
                               created_at=datetime.now() - timedelta(days=i % 5)))
        db.commit()
        zero_id = zero.id
        db.close()
        r = client.get("/api/v1/predictions/score", params={"course_id": zero_id}, headers=s_auth)
        record("BB-12", "边界：12 条行为但章节完成率为 0", "EC7",
               "GET course_id=%d" % zero_id, r.status_code, r.json())

        # ---- 【Mock】模型不可用（替换模型的就绪状态，不是真实推理）
        from app.services import prediction_service

        manager = prediction_service._manager()
        original_ready = type(manager).mlp_ready
        type(manager).mlp_ready = property(lambda self: False)
        try:
            r = client.get("/api/v1/predictions/score", params={"course_id": rich_course}, headers=s_auth)
            record("BB-13", "【Mock】模型未加载（mlp_ready=False）", "EC8",
                   "GET course_id=%d" % rich_course, r.status_code, r.json())
        finally:
            type(manager).mlp_ready = original_ready

        # ---- 【Mock】推理异常（替换 predict_level 使其抛异常）
        original_predict = prediction_service.predict_level

        def boom(*args, **kwargs):
            raise RuntimeError("boom")

        prediction_service.predict_level = boom
        try:
            r = client.get("/api/v1/predictions/score", params={"course_id": rich_course}, headers=s_auth)
            record("BB-14", "【Mock】推理过程抛出异常", "EC8",
                   "GET course_id=%d" % rich_course, r.status_code, r.json())
        finally:
            prediction_service.predict_level = original_predict

        # ---- 学习行为变化后的再次预测（真实数据变化，非 Mock）
        db = SessionLocal()
        change = Course(category_id=1, teacher_id=student_id, title="行为变化课程",
                        difficulty="beginner", status="published", created_at=datetime.now())
        db.add(change)
        db.flush()
        chapter = ChapterModel(course_id=change.id, title="第一章", sort_order=1, estimated_minutes=10)
        db.add(chapter)
        db.flush()
        db.add(Enrollment(student_id=student_id, course_id=change.id, status="active"))
        db.add(LearningProgress(student_id=student_id, chapter_id=chapter.id, progress_percent=100,
                                is_completed=True, completed_at=datetime.now()))
        for i in range(12):
            db.add(LearningLog(student_id=student_id, course_id=change.id, chapter_id=chapter.id,
                               action_type="study", duration_seconds=300,
                               created_at=datetime.now() - timedelta(days=i % 5)))
        db.commit()
        change_id = change.id
        db.close()
        first = client.get("/api/v1/predictions/score", params={"course_id": change_id}, headers=s_auth)
        record("BB-15", "行为变化前", "EC16", "GET course_id=%d" % change_id,
               first.status_code, first.json())
        db = SessionLocal()
        for i in range(40):
            db.add(LearningLog(student_id=student_id, course_id=change_id, chapter_id=chapter.id,
                               action_type="study", duration_seconds=1800,
                               created_at=datetime.now()))
        db.commit()
        db.close()
        second = client.get("/api/v1/predictions/score", params={"course_id": change_id}, headers=s_auth)
        record("BB-16", "行为变化后（新增大量学习时长）", "EC16", "GET course_id=%d" % change_id,
               second.status_code, second.json())

    # 16 组合判定表（真实调用 ml.inference.predictor.evaluate_conditions）
    import itertools

    from ml.inference.predictor import evaluate_conditions, generate_learning_advice

    table = []
    for c1, c2, c3, c4 in itertools.product([False, True], repeat=4):
        features = {
            "completed_chapter_ratio": 0.3 if c1 else 0.8,
            "recent_7d_minutes": 30.0 if c2 else 120.0,
            "graded_assignment_mean_score": 0.5 if c3 else 0.9,
        }
        confidence = 0.4 if c4 else 0.8
        conditions = evaluate_conditions(features, confidence)
        advice = generate_learning_advice(features, confidence)
        table.append({
            "C1": c1, "C2": c2, "C3": c3, "C4": c4,
            "conditions": conditions, "triggered": advice["triggered"],
            "advice_count": len(advice["advice"]),
        })
    with (Path(__file__).resolve().parent / "decision_table.json").open("w", encoding="utf-8") as f:
        json.dump(table, f, ensure_ascii=False, indent=1)

    with (Path(__file__).resolve().parent / "probe_results.json").open("w", encoding="utf-8") as f:
        json.dump(RESULTS, f, ensure_ascii=False, indent=1)
    print("wrote probe_results.json (%d cases) and decision_table.json (16 rows)" % len(RESULTS))


if __name__ == "__main__":
    main()
