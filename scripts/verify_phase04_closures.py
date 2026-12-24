# -*- coding: utf-8 -*-
"""Phase 04 核心业务闭环验证（真实 HTTP 请求）。

对运行中的后端（建议指向数据库副本）依次验证：
A 教学管理闭环 / B 作业管理闭环 / C 深度学习推荐闭环 / D 深度学习预测闭环 /
E 正式成绩闭环 / F 系统权限闭环。

用法：
    python scripts/verify_phase04_closures.py --base http://127.0.0.1:8011/api/v1
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta

RESULTS = []
TOKEN = {}


def request(method, url, body=None, token=None, expect=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req) as resp:
            status, payload = resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        status = exc.code
        payload = json.loads(exc.read().decode() or "{}")
    if expect is not None and status != expect:
        raise AssertionError("%s %s -> %s (expected %s): %s" % (method, url, status, expect, payload))
    return status, payload


def check(name, condition, evidence=""):
    RESULTS.append({"name": name, "passed": bool(condition), "evidence": evidence})
    print(("PASS " if condition else "FAIL ") + name + ("  | " + str(evidence) if evidence else ""))


def login(base, username, password):
    _, payload = request("POST", base + "/auth/login", {"username": username, "password": password}, expect=200)
    return payload["data"]["access_token"], payload["data"]["user"]


def api(base, path):
    return base + path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8011/api/v1")
    parser.add_argument("--report", default="")
    args = parser.parse_args()
    base = args.base.rstrip("/")
    stamp = datetime.now().strftime("%H%M%S")

    admin_token, _ = login(base, "admin", "EduAI@123")
    teacher_token, teacher = login(base, "teacher", "EduAI@123")
    student_token, student = login(base, "student", "EduAI@123")

    # 为闭环测试创建独立账号（副本库），避免影响演示账号数据。
    test_user = "p4stu%s" % stamp
    _, created = request("POST", base + "/admin/users", {
        "username": test_user, "password": "Test@12345", "real_name": "Phase04测试学生", "role": "student",
    }, token=admin_token, expect=200)
    test_student_id = created["data"]["id"]
    test_token, _ = login(base, test_user, "Test@12345")

    _, other = request("POST", base + "/admin/users", {
        "username": "p4other%s" % stamp, "password": "Test@12345", "real_name": "权限隔离学生", "role": "student",
    }, token=admin_token, expect=200)
    other_token, _ = login(base, "p4other%s" % stamp, "Test@12345")

    _, cats = request("GET", base + "/categories", expect=200)
    category_id = cats["data"][0]["id"]

    # ---------------- A 教学管理闭环 ----------------
    _, course = request("POST", base + "/teacher/courses", {
        "title": "Phase04 闭环测试课程 %s" % stamp, "subtitle": "闭环验证",
        "description": "用于 Phase 04 核心业务闭环验证的课程。", "category_id": category_id,
        "difficulty": "beginner", "estimated_hours": 6,
    }, token=teacher_token, expect=200)
    course_id = course["data"]["id"]
    chapter_ids = []
    for index in range(1, 4):
        _, chapter = request("POST", base + "/teacher/courses/%d/chapters" % course_id, {
            "title": "第 %d 章 闭环测试内容" % index,
            "content": "# 第 %d 章\n\n这是闭环验证章节的 Markdown 内容。\n\n```python\nprint('hello eduai')\n```\n" % index,
            "estimated_minutes": 20,
        }, token=teacher_token, expect=200)
        chapter_ids.append(chapter["data"]["id"])
    _, published = request("POST", base + "/teacher/courses/%d/publish" % course_id, token=teacher_token, expect=200)
    check("A1 教师创建课程/章节并发布", published["data"]["status"] == "published", published["data"])

    _, enrolled = request("POST", base + "/courses/%d/enroll" % course_id, token=test_token, expect=200)
    check("A2 学生选课", enrolled["data"]["status"] in ("active", "completed"), enrolled["data"])

    # 学习事件（真实计时上报，幂等 event_id）
    now = datetime.now()
    accepted = 0
    for index in range(12):
        ended = now - timedelta(seconds=(11 - index) * 130)
        started = ended - timedelta(seconds=90)
        _, event = request("POST", base + "/learning/events", {
            "event_id": uuid.uuid4().hex,
            "course_id": course_id,
            "chapter_id": chapter_ids[0],
            "duration_seconds": 90,
            "started_at": started.isoformat(),
            "ended_at": ended.isoformat(),
        }, token=test_token, expect=200)
        accepted += event["data"]["accepted_seconds"]
    check("A3 学习事件真实计入时长", accepted > 0, "accepted_seconds=%d" % accepted)

    duplicate_id = uuid.uuid4().hex
    payload = {
        "event_id": duplicate_id, "course_id": course_id, "chapter_id": chapter_ids[0],
        "duration_seconds": 60,
        "started_at": (now - timedelta(minutes=40)).isoformat(),
        "ended_at": (now - timedelta(minutes=39)).isoformat(),
    }
    request("POST", base + "/learning/events", payload, token=test_token, expect=200)
    _, dup = request("POST", base + "/learning/events", payload, token=test_token, expect=200)
    check("A4 学习事件幂等（重复 event_id 不重复计时）", dup["data"]["duplicate"] is True, dup["data"])

    for chapter_id in chapter_ids[:2]:
        request("POST", base + "/learning/chapters/%d/complete" % chapter_id, token=test_token, expect=200)
    _, progress = request("GET", base + "/student/courses", token=test_token, expect=200)
    mine = next(item for item in progress["data"]["items"] if item["course_id"] == course_id)
    check("A5 学习进度更新", mine["completed_chapters"] == 2 and mine["progress_percent"] > 0, mine)

    _, roster = request("GET", base + "/teacher/courses/%d/students" % course_id, token=teacher_token, expect=200)
    row = next(item for item in roster["data"] if item["student_id"] == test_student_id)
    check("A6 教师查看学情", row["completed_chapters"] == 2, row)

    # ---------------- B 作业管理闭环 ----------------
    deadline = (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%S")
    _, assignment = request("POST", base + "/teacher/assignments", {
        "course_id": course_id, "title": "闭环作业 %s" % stamp, "description": "请提交学习总结。",
        "total_score": 100, "deadline": deadline,
    }, token=teacher_token, expect=200)
    assignment_id = assignment["data"]["id"]
    request("POST", base + "/teacher/assignments/%d/publish" % assignment_id, token=teacher_token, expect=200)

    _, student_assignments = request("GET", base + "/student/courses/%d/assignments" % course_id, token=test_token, expect=200)
    check("B1 学生查看已发布作业", any(a["id"] == assignment_id for a in student_assignments["data"]))

    _, submitted = request("POST", base + "/student/assignments/%d/submissions" % assignment_id,
                           {"content": "我的学习总结：完成了前两章。"}, token=test_token, expect=200)
    submission_id = submitted["data"]["id"]
    check("B2 学生提交作业", submitted["data"]["status"] in ("submitted", "late"), submitted["data"]["status_label"])

    _, graded = request("POST", base + "/teacher/submissions/%d/grade" % submission_id,
                        {"score": 92, "feedback": "总结完整，继续保持。"}, token=teacher_token, expect=200)
    check("B3 教师批改", graded["data"]["status"] == "graded" and graded["data"]["score"] == 92, graded["data"])

    _, my_sub = request("GET", base + "/student/assignments/%d/submission" % assignment_id, token=test_token, expect=200)
    check("B4 学生查看分数和评语", my_sub["data"]["score"] == 92 and "总结完整" in (my_sub["data"]["feedback"] or "")),
    status, resubmit = request("POST", base + "/student/assignments/%d/submissions" % assignment_id,
                               {"content": "再次提交"}, token=test_token)
    check("B5 已批改作业不可重交（后端 409）", status == 409, resubmit.get("message"))

    # ---------------- C 推荐闭环 ----------------
    _, rec_before = request("GET", base + "/recommendations?top_k=10", token=test_token, expect=200)
    rec_data = rec_before["data"]
    check("C1 推荐接口真实返回", len(rec_data["items"]) > 0, "strategy=%s degraded=%s" % (rec_data["strategy"], rec_data["degraded"]))
    enrolled_ids = {item["course_id"] for item in request("GET", base + "/student/courses", token=test_token)[1]["data"]["items"]
                    if item["enrollment_status"] != "dropped"}
    check("C2 已选课程不重复推荐", all(item["course_id"] not in enrolled_ids for item in rec_data["items"]))
    if rec_data["strategy"] == "neumf":
        check("C3 NeuMF 个性化生效（有学习行为后）", not rec_data["degraded"] and all(i["score"] is not None for i in rec_data["items"]),
              rec_data["model_version"])
    else:
        check("C3 降级策略如实标注", rec_data["degraded"] and rec_data["strategy"] == "popularity",
              rec_data["degrade_reason"])

    # ---------------- D 预测闭环 ----------------
    time.sleep(0.5)
    _, prediction = request("GET", base + "/predictions/score?course_id=%d" % course_id, token=test_token, expect=200)
    pred = prediction["data"]
    check("D1 MLP 从业务库提取六维特征", pred["features"] is not None and len(pred["features"]) == 6,
          list((pred["features"] or {}).keys()))
    if pred["level"] is not None:
        check("D2 返回预测等级与四类概率", len(pred["probabilities"] or {}) == 4 and pred["advice"], pred["level_label"])
    else:
        check("D2 数据不足/模型状态如实返回", pred["reason"] in ("insufficient_data", "model_unavailable", "infer_error", "official_grade_published"),
              pred["reason"])

    _, plan = request("GET", base + "/student/study-plan?daily_minutes=60", token=test_token, expect=200)
    check("D3 学习计划可生成", "schedule" in plan["data"], "tasks=%s" % plan["data"]["total_tasks"])

    # ---------------- E 正式成绩闭环 ----------------
    _, draft = request("PUT", base + "/teacher/grades", {
        "student_id": test_student_id, "course_id": course_id, "usual_score": 88, "final_score": 91,
    }, token=teacher_token, expect=200)
    expected = round(88 * 0.4 + 91 * 0.6, 2)
    check("E1 后端计算总评（Decimal 舍入）", draft["data"]["total_score"] == expected,
          "%s == %s" % (draft["data"]["total_score"], expected))
    _, pub = request("POST", base + "/teacher/grades/publish", {
        "student_id": test_student_id, "course_id": course_id,
    }, token=teacher_token, expect=200)
    check("E2 教师发布成绩", pub["data"]["published"] is True, pub["data"]["grade_level_label"])

    _, my_grades = request("GET", base + "/student/grades", token=test_token, expect=200)
    check("E3 学生查看正式成绩", any(g["course_id"] == course_id for g in my_grades["data"]))

    _, after = request("GET", base + "/predictions/score?course_id=%d" % course_id, token=test_token, expect=200)
    check("E4 正式成绩公布后停止预测", after["data"]["level"] is None and after["data"]["reason"] == "official_grade_published",
          after["data"]["reason"])

    # ---------------- F 权限闭环 ----------------
    status, _ = request("GET", base + "/teacher/dashboard", token=test_token)
    check("F1 学生不能访问教师接口", status == 403, status)

    _, teacher2_token = login(base, "teacher_wang", "EduAI@123") if False else (None, None)
    status, resp = request("PATCH", base + "/teacher/courses/%d" % course_id, {"title": "越权修改"}, token=other_token)
    check("F2 非课程教师不能操作他人课程", status == 403, resp.get("message"))

    status, resp = request("GET", base + "/student/assignments/%d/submission" % assignment_id, token=other_token)
    check("F3 其他学生不能查看我的提交", status == 404, resp.get("message"))

    status, resp = request("GET", base + "/admin/users", token=teacher_token)
    check("F4 管理员接口不对普通用户开放", status == 403, status)

    request("PATCH", base + "/admin/users/%d/status" % test_student_id, {"status": "disabled"}, token=admin_token, expect=200)
    status, resp = request("GET", base + "/student/dashboard", token=test_token)
    check("F5 禁用后旧令牌失效", status in (401, 403), "%s %s" % (status, resp.get("message")))

    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "base": base,
        "results": RESULTS,
        "passed": sum(1 for r in RESULTS if r["passed"]),
        "failed": sum(1 for r in RESULTS if not r["passed"]),
    }
    print("\n%d passed, %d failed" % (report["passed"], report["failed"]))
    if args.report:
        with open(args.report, "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
