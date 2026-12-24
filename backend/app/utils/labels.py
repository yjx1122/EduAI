from datetime import datetime

DIFFICULTY_LABELS = {
    "beginner": "入门",
    "intermediate": "进阶",
    "advanced": "高级",
}

ROLE_LABELS = {
    "student": "学生",
    "teacher": "教师",
    "admin": "管理员",
}

STATUS_LABELS = {
    "active": "正常",
    "disabled": "已禁用",
    "draft": "草稿",
    "published": "已发布",
    "archived": "已归档",
}

GRADE_LEVEL_LABELS = {
    "excellent": "优秀",
    "good": "良好",
    "medium": "中等",
    "poor": "较差",
}

ASSIGNMENT_STATUS_LABELS = {
    "draft": "草稿",
    "published": "已发布",
    "closed": "已关闭",
}

SUBMISSION_STATUS_LABELS = {
    "submitted": "已提交",
    "late": "迟交",
    "graded": "已批改",
}


def difficulty_label(value: str) -> str:
    return DIFFICULTY_LABELS.get(value, value)


def greeting_by_hour(now: datetime = None) -> str:
    hour = (now or datetime.now()).hour
    if hour < 6:
        return "夜深了"
    if hour < 12:
        return "上午好"
    if hour < 14:
        return "中午好"
    if hour < 18:
        return "下午好"
    return "晚上好"
