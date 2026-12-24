from typing import List, Optional

from pydantic import BaseModel


class DashboardUser(BaseModel):
    id: int
    real_name: str
    avatar: Optional[str] = None
    username: str = ""
    role: str = ""


class StudentSummary(BaseModel):
    active_course_count: int
    completed_course_count: int
    total_study_hours: float
    pending_assignment_count: int


class WeeklyActivityPoint(BaseModel):
    date: str
    label: str
    minutes: int


class ContinueLearningItem(BaseModel):
    course_id: int
    course_title: str
    cover: Optional[str] = None
    progress_percent: int
    next_chapter_id: Optional[int] = None
    next_chapter_title: Optional[str] = None
    last_studied_at: Optional[str] = None


class MyCourseItem(BaseModel):
    course_id: int
    title: str
    cover: Optional[str] = None
    category_name: str
    teacher_name: str
    progress_percent: int
    status: str


class PendingAssignmentItem(BaseModel):
    id: int
    title: str
    course_id: int
    course_title: str
    deadline: str
    days_left: Optional[int] = None
    is_overdue: bool = False


class FeaturedCourseItem(BaseModel):
    id: int
    title: str
    cover: Optional[str] = None
    category_name: str
    teacher_name: str
    estimated_hours: int
    difficulty: str
    difficulty_label: str


class StudentDashboardData(BaseModel):
    user: DashboardUser
    greeting: str
    summary: StudentSummary
    weekly_activity: List[WeeklyActivityPoint]
    continue_learning: List[ContinueLearningItem]
    my_courses: List[MyCourseItem]
    pending_assignments: List[PendingAssignmentItem]
    featured_courses: List[FeaturedCourseItem]


class TeacherCourseItem(BaseModel):
    id: int
    title: str
    cover: Optional[str] = None
    category_name: str
    difficulty: str
    status: str
    chapter_count: int
    student_count: int


class RecentSubmissionItem(BaseModel):
    id: int
    student_name: str
    assignment_title: str
    course_title: str
    submitted_at: str
    status: str
    score: Optional[float] = None


class TeacherDashboardData(BaseModel):
    user: DashboardUser
    greeting: str
    course_count: int
    student_count: int
    pending_grading_count: int
    graded_count: int
    courses: List[TeacherCourseItem]
    recent_submissions: List[RecentSubmissionItem]


class RoleDistributionItem(BaseModel):
    role: str
    label: str
    count: int


class CategoryDistributionItem(BaseModel):
    name: str
    count: int


class RecentUserItem(BaseModel):
    id: int
    username: str
    real_name: str
    role: str
    status: str
    created_at: str


class AdminStats(BaseModel):
    user_total: int
    student_count: int
    teacher_count: int
    admin_count: int
    course_total: int
    published_course_count: int
    enrollment_count: int
    assignment_count: int
    learning_log_count: int


class AdminDashboardData(BaseModel):
    stats: AdminStats
    role_distribution: List[RoleDistributionItem]
    category_distribution: List[CategoryDistributionItem]
    recent_users: List[RecentUserItem]
    system_status: dict
