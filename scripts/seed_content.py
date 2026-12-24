# -*- coding: utf-8 -*-
"""演示数据的内容定义：分类、教师、课程素材与学生姓名。

课程章节素材分别位于 seed_courses_a 与 seed_courses_b，此处负责汇总并渲染为 Markdown。
"""

from seed_courses_a import COURSES_A
from seed_courses_b import COURSES_B

CATEGORIES = [
    ("编程开发", "以语言与工程实践为核心的编程类课程", "code", 1),
    ("计算机基础", "操作系统、网络、数据库等底层基础", "cpu", 2),
    ("人工智能", "机器学习与深度学习方向", "brain", 3),
    ("数据科学", "数据分析、统计与可视化", "chart", 4),
    ("软件工程", "需求、设计、测试与项目管理", "git", 5),
    ("Web技术", "前端框架与 Web 应用开发", "globe", 6),
]

# (登录用户名, 姓名, 邮箱, 头像)
TEACHERS = [
    ("teacher", "陈老师", "chen@eduai.local", "/assets/avatars/teacher-chen.svg"),
    ("teacher_wang", "王丽华", "wang@eduai.local", "/assets/avatars/teacher-wang.svg"),
    ("teacher_li", "李建国", "li@eduai.local", "/assets/avatars/teacher-li.svg"),
]

ADMIN = ("admin", "系统管理员", "admin@eduai.local", "/assets/avatars/admin.svg")
DEMO_STUDENT = ("student", "林同学", "student@eduai.local", "/assets/avatars/student.svg")

OTHER_STUDENT_NAMES = [
    "赵子涵", "钱思远", "孙雨桐", "李泽宇", "周可欣", "吴博文", "郑雅静", "王浩然",
    "冯若曦", "陈嘉豪", "褚明轩", "卫诗琪", "蒋天佑", "沈书瑶", "韩一鸣", "杨子墨",
    "朱文清", "秦语晨", "许安然", "何俊熙", "吕思彤", "施予宁", "张沐阳", "孔令仪",
    "曹俊杰", "严佳怡", "华雨泽", "金晓彤", "魏子谦",
]

STUDENT_AVATARS = [
    "/assets/avatars/student.svg",
    "/assets/avatars/student-2.svg",
    "/assets/avatars/student-3.svg",
]

COURSES = COURSES_A + COURSES_B


def lesson_md(course_title, chapter_title, goal, points, practice):
    """把结构化章节素材渲染为可阅读的 Markdown 教程。"""
    lines = ["## 学习目标", "", goal, "", "## 核心知识点", ""]
    for index, (term, body) in enumerate(points, 1):
        lines.extend(["### %d. %s" % (index, term), "", body, ""])
    lines.extend(
        [
            "## 动手实践",
            "",
            practice,
            "",
            "## 本节小结",
            "",
            "本节围绕「%s」中的「%s」展开，重点是 %s 等核心概念。"
            % (course_title, chapter_title, "、".join(p[0] for p in points[:2])),
            "",
            "建议先理解概念，再回到代码或实验环境完整复现一遍，确认结果符合预期后再进入下一节。",
            "",
        ]
    )
    return "\n".join(lines)
