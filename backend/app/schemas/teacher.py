from typing import List, Optional

from pydantic import BaseModel, Field


# ---------- 课程 ----------
class TeacherCourseCard(BaseModel):
    id: int
    title: str
    subtitle: Optional[str] = None
    cover: Optional[str] = None
    category_id: int
    category_name: str
    teacher_name: str
    difficulty: str
    difficulty_label: str
    status: str
    status_label: str
    chapter_count: int
    student_count: int
    estimated_hours: int
    updated_at: str


class TeacherCourseListData(BaseModel):
    items: List[TeacherCourseCard]
    total: int
    page: int
    page_size: int
    draft_count: int = 0
    published_count: int = 0
    archived_count: int = 0


class CourseCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=128)
    subtitle: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    category_id: int
    difficulty: str = "beginner"
    estimated_hours: int = Field(12, ge=0, le=1000)
    cover: Optional[str] = None


class CourseUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=128)
    subtitle: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    category_id: Optional[int] = None
    difficulty: Optional[str] = None
    estimated_hours: Optional[int] = Field(None, ge=0, le=1000)
    cover: Optional[str] = None


class CourseManageResult(BaseModel):
    id: int
    title: str
    status: str
    status_label: str
    message: str


# ---------- 章节 ----------
class ChapterEditorItem(BaseModel):
    id: int
    title: str
    sort_order: int
    estimated_minutes: int
    content: str
    has_learning_records: bool
    updated_at: str


class ChapterCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=128)
    content: str = ""
    estimated_minutes: int = Field(30, ge=1, le=600)


class ChapterUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=128)
    content: Optional[str] = None
    estimated_minutes: Optional[int] = Field(None, ge=1, le=600)


class ChapterOrderRequest(BaseModel):
    chapter_ids: List[int] = Field(..., min_length=1)


# ---------- 学生学情 ----------
class StudentProgressItem(BaseModel):
    student_id: int
    real_name: str
    username: str
    avatar: Optional[str] = None
    enrolled_at: str
    completed_chapters: int
    total_chapters: int
    progress_percent: int
    study_hours: float
    last_studied_at: Optional[str] = None
    learning_status: str
    learning_status_label: str
    completed_chapter_titles: List[str] = []
    reminder: Optional[str] = None
