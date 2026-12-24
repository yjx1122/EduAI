from typing import List, Optional

from pydantic import BaseModel, ConfigDict


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    icon: Optional[str] = None


# ---------- 课程中心 ----------
class CourseCardOut(BaseModel):
    id: int
    title: str
    subtitle: Optional[str] = None
    cover: Optional[str] = None
    difficulty: str
    difficulty_label: str = ""
    estimated_hours: int
    category_id: int = 0
    category_name: str
    teacher_name: str
    status: str = "published"
    chapter_count: int = 0
    student_count: int = 0
    is_enrolled: bool = False
    enrollment_status: Optional[str] = None
    learning_status: str = "available"  # available / not_started / in_progress / completed / archived
    progress_percent: int = 0


class ChapterBrief(BaseModel):
    id: int
    title: str
    sort_order: int
    estimated_minutes: int


class ChapterDetail(ChapterBrief):
    content: Optional[str] = None


class ChapterLearningItem(ChapterBrief):
    is_completed: bool = False
    progress_percent: int = 0
    study_seconds: int = 0
    last_studied_at: Optional[str] = None


class CourseDetailOut(BaseModel):
    id: int
    title: str
    subtitle: Optional[str] = None
    description: Optional[str] = None
    cover: Optional[str] = None
    difficulty: str
    difficulty_label: str = ""
    estimated_hours: int
    status: str
    category_id: int = 0
    category_name: str
    teacher_name: str
    is_enrolled: bool = False
    enrollment_status: Optional[str] = None
    can_enroll: bool = False
    can_learn: bool = False
    chapter_count: int = 0
    student_count: int = 0
    completed_chapter_count: int = 0
    progress_percent: int = 0
    last_chapter_id: Optional[int] = None
    chapters: List[ChapterDetail] = []


class CourseListData(BaseModel):
    items: List[CourseCardOut]
    total: int
    page: int
    page_size: int


class EnrollResult(BaseModel):
    course_id: int
    enrollment_id: int
    status: str
    message: str
    progress_percent: int = 0
    next_chapter_id: Optional[int] = None


# ---------- 我的课程 ----------
class MyCourseDetailItem(BaseModel):
    course_id: int
    title: str
    cover: Optional[str] = None
    category_name: str
    teacher_name: str
    difficulty_label: str
    estimated_hours: int
    course_status: str
    enrollment_status: str
    learning_status: str
    completed_chapters: int
    total_chapters: int
    progress_percent: int
    study_hours: float
    last_studied_at: Optional[str] = None
    next_chapter_id: Optional[int] = None
    next_chapter_title: Optional[str] = None
    can_drop: bool = True
    drop_block_reason: Optional[str] = None


class MyCoursesSummary(BaseModel):
    total: int
    learning: int
    completed: int
    history: int
    total_study_hours: float


class MyCoursesData(BaseModel):
    summary: MyCoursesSummary
    items: List[MyCourseDetailItem]


# ---------- 在线学习 ----------
class LearningChapterItem(BaseModel):
    id: int
    title: str
    sort_order: int
    estimated_minutes: int
    is_completed: bool
    progress_percent: int


class LearningCourseInfo(BaseModel):
    id: int
    title: str
    teacher_name: str
    category_name: str
    status: str
    chapter_count: int
    completed_chapters: int
    progress_percent: int
    total_study_seconds: int


class ChapterContentOut(BaseModel):
    course: LearningCourseInfo
    chapter: ChapterDetail
    chapters: List[LearningChapterItem]
    prev_chapter_id: Optional[int] = None
    next_chapter_id: Optional[int] = None
    is_completed: bool = False
    is_course_completed: bool = False


class CompleteResult(BaseModel):
    chapter_id: int
    already_completed: bool
    completed_chapters: int
    chapter_count: int
    progress_percent: int
    is_course_completed: bool
    next_chapter_id: Optional[int] = None
    next_chapter_title: Optional[str] = None


# ---------- 学习事件 ----------
class LearningEventRequest(BaseModel):
    event_id: str
    course_id: int
    chapter_id: int
    duration_seconds: int
    started_at: Optional[str] = None
    ended_at: Optional[str] = None


class LearningEventResult(BaseModel):
    event_id: str
    accepted_seconds: int
    duplicate: bool = False
    chapter_study_seconds: int = 0
    total_study_seconds: int = 0
