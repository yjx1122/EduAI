# -*- coding: utf-8 -*-
"""Phase 04 真实浏览器验证与截图（Playwright + Chromium）。

以真实前端页面（Vite 开发服务器）登录三种角色，访问核心页面并保存截图。
每个页面同时断言关键文字，避免“只截图不验证”。每种角色使用独立的浏览器
上下文（相当于独立浏览器会话），互不共享登录状态。

用法：
    PLAYWRIGHT_BROWSERS_PATH=<project>/.cache/ms-playwright \
    LD_LIBRARY_PATH=<project>/.cache/browser-libs/usr/lib/x86_64-linux-gnu \
    FONTCONFIG_FILE=<project>/.cache/browser-libs/fonts.conf \
    python scripts/phase04_browser_check.py --base http://127.0.0.1:5173 \
        --out docs/screenshots/phase04 --report docs/phase04/browser_results.json
"""

import argparse
import json
import re
from pathlib import Path

from playwright.sync_api import Browser, Page, sync_playwright

PASSWORD = "EduAI@123"
LAUNCH_ARGS = ["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"]

# (角色, 页面键, 路径, 截图文件, 必须出现的文字)
PAGES = [
    ("student", "course-center", "/courses", "03_course_center.png", "课程中心"),
    ("student", "my-courses", "/student/courses", "04_my_courses.png", "已选课程的学习进度"),
    ("student", "recommendations", "/student/recommendations", "05_recommendations.png", "智能课程推荐"),
    ("student", "prediction", "/student/prediction", "06_score_prediction.png", "AI 学习成绩预测"),
    ("student", "analytics", "/student/analytics", "07_learning_analytics.png", "学习分析"),
    ("student", "plan", "/student/plan", "08_study_plan.png", "学习计划"),
    ("student", "assignments", "/student/assignments", "09_student_assignments.png", "我的作业"),
    ("student", "grades", "/student/grades", "10_student_grades.png", "我的成绩"),
    ("teacher", "dashboard", "/teacher/dashboard", "11_teacher_dashboard.png", "你负责的课程"),
    ("teacher", "courses", "/teacher/courses", "12_teacher_courses.png", "创建、编辑、发布与归档"),
    ("teacher", "assignments", "/teacher/assignments", "13_teacher_assignments.png", "创建、发布、关闭作业"),
    ("teacher", "grades", "/teacher/grades", "14_teacher_grades.png", "总评由后端计算"),
    ("admin", "dashboard", "/admin/dashboard", "15_admin_dashboard.png", "平台用户、课程与学习数据的整体概况"),
    ("admin", "users", "/admin/users", "16_admin_users.png", "搜索、创建、启停账号与重置密码"),
    ("admin", "courses", "/admin/courses", "17_admin_courses.png", "查看全平台课程"),
    ("admin", "categories", "/admin/categories", "18_admin_categories.png", "维护课程分类"),
    ("admin", "system", "/admin/system", "19_system_status.png", "NeuMF 课程推荐模型"),
]


def new_session(browser: Browser, base: str, username: str, console_errors: list):
    """打开独立的浏览器上下文并登录，返回已登录页面。"""
    context = browser.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN")
    page = context.new_page()
    page.on("console", lambda msg: console_errors.append("[%s] %s" % (username, msg.text)) if msg.type == "error" else None)
    page.on("pageerror", lambda exc: console_errors.append("[%s] %s" % (username, exc)))
    page.goto(base + "/login", wait_until="networkidle")
    page.get_by_placeholder("用户名").fill(username)
    page.get_by_placeholder("密码").fill(PASSWORD)
    page.get_by_role("button", name="登录").click()
    page.wait_for_url(re.compile(r"/(student|teacher|admin)/"), timeout=20000)
    return context, page


def record(results, page: Page, role: str, key: str, filename: str, out: Path, expected: str):
    body = page.inner_text("body")
    ok = expected in body
    page.screenshot(path=str(out / filename), full_page=True)
    results.append({
        "role": role, "page": key, "path": page.url,
        "screenshot": str(out / filename), "expected": expected, "passed": ok,
    })
    print(("PASS " if ok else "FAIL ") + role + " " + key + ("  (missing: %s)" % expected if not ok else ""))
    return ok


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:5173")
    parser.add_argument("--out", default="docs/screenshots/phase04")
    parser.add_argument("--report", default="docs/phase04/browser_results.json")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    results = []
    console_errors = []

    with sync_playwright() as p:
        browser = p.chromium.launch(args=LAUNCH_ARGS)
        sessions = {}

        for role, key, path, filename, expected in PAGES:
            if role not in sessions:
                sessions[role] = new_session(browser, args.base, role, console_errors)
            _, page = sessions[role]
            page.goto(args.base + path, wait_until="networkidle")
            page.wait_for_timeout(600)
            record(results, page, role, key, filename, out, expected)

        # ---- 学生首页（登录后的默认页） ----
        _, student_page = sessions["student"]
        student_page.goto(args.base + "/student/home", wait_until="networkidle")
        student_page.wait_for_timeout(600)
        record(results, student_page, "student", "home", "02_student_home.png", out, "这里是你的学习概览")

        # ---- 在线学习：进入第一个课程的下一章，验证计时器真实运行 ----
        student_page.goto(args.base + "/student/courses", wait_until="networkidle")
        student_page.get_by_role("button", name="继续学习").first.click()
        student_page.wait_for_url(re.compile(r"/student/learn/\d+/\d+"), timeout=20000)
        student_page.wait_for_timeout(3500)
        body = student_page.inner_text("body")
        timer_ok = "本次学习" in body and "计时中" in body
        student_page.screenshot(path=str(out / "20_online_learning.png"), full_page=True)
        results.append({"role": "student", "page": "learning", "path": student_page.url,
                        "screenshot": str(out / "20_online_learning.png"), "expected": "本次学习 计时中", "passed": timer_ok})
        print(("PASS " if timer_ok else "FAIL ") + "student learning page with running timer")

        # ---- 教师：学情 / 章节编辑器 / 作业批改 ----
        _, teacher_page = sessions["teacher"]
        teacher_page.goto(args.base + "/teacher/courses", wait_until="networkidle")
        teacher_page.get_by_role("button", name="学情").first.click()
        teacher_page.wait_for_url(re.compile(r"/teacher/courses/\d+/students"), timeout=20000)
        teacher_page.wait_for_timeout(800)
        record(results, teacher_page, "teacher", "students", "21_teacher_students.png", out, "学生学情")

        teacher_page.goto(args.base + "/teacher/courses", wait_until="networkidle")
        teacher_page.get_by_role("button", name="章节").first.click()
        teacher_page.wait_for_url(re.compile(r"/teacher/courses/\d+/chapters"), timeout=20000)
        teacher_page.wait_for_timeout(800)
        record(results, teacher_page, "teacher", "chapters", "22_teacher_chapter_editor.png", out, "章节目录")

        teacher_page.goto(args.base + "/teacher/assignments", wait_until="networkidle")
        teacher_page.get_by_role("button", name="提交与批改").first.click()
        teacher_page.wait_for_url(re.compile(r"/teacher/assignments/\d+"), timeout=20000)
        teacher_page.wait_for_timeout(800)
        record(results, teacher_page, "teacher", "grading", "23_teacher_grading.png", out, "学生提交")

        # ---- 权限：学生上下文直接访问教师页面应被拦截到 403 ----
        student_page.goto(args.base + "/teacher/dashboard", wait_until="networkidle")
        student_page.wait_for_timeout(600)
        page_url = student_page.url
        forbidden = "/403" in page_url
        student_page.screenshot(path=str(out / "24_role_guard.png"), full_page=True)
        results.append({"role": "student", "page": "role-guard", "path": page_url,
                        "screenshot": str(out / "24_role_guard.png"), "expected": "403", "passed": forbidden})
        print(("PASS " if forbidden else "FAIL ") + "student blocked from teacher page")

        for context, _ in sessions.values():
            context.close()
        browser.close()

    report = {
        "base": args.base,
        "results": results,
        "console_errors": console_errors,
        "passed": sum(1 for r in results if r["passed"]),
        "failed": sum(1 for r in results if not r["passed"]),
    }
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n%d passed, %d failed, %d console errors" % (report["passed"], report["failed"], len(console_errors)))
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
