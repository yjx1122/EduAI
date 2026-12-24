from typing import List, Optional

from pydantic import BaseModel, Field


class AssignmentCreateRequest(BaseModel):
    course_id: int = Field(..., ge=1)
    title: str = Field(..., min_length=1, max_length=128)
    description: Optional[str] = None
    total_score: int = Field(100, gt=0, le=1000)
    deadline: str = Field(..., description="截止时间，ISO 8601，例如 2026-12-31T18:00:00")


class AssignmentUpdateRequest(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=128)
    description: Optional[str] = None
    total_score: Optional[int] = Field(None, gt=0, le=1000)
    deadline: Optional[str] = None


class AssignmentItem(BaseModel):
    id: int
    course_id: int
    course_title: str
    title: str
    description: Optional[str] = None
    total_score: int
    deadline: str
    status: str
    status_label: str
    created_at: str
    updated_at: str
    submission_count: int = 0
    enrolled_count: int = 0
    graded_count: int = 0


class AssignmentStatistics(BaseModel):
    assignment_id: int
    enrolled_count: int
    submitted_count: int
    not_submitted: List[str]
    submission_rate: float
    average_score: Optional[float] = None
    highest_score: Optional[float] = None
    lowest_score: Optional[float] = None
    graded_count: int = 0


class SubmissionItem(BaseModel):
    id: int
    assignment_id: int
    assignment_title: str
    student_id: int
    student_name: str
    content: str
    submitted_at: str
    status: str
    status_label: str
    is_late: bool
    score: Optional[float] = None
    feedback: Optional[str] = None
    graded_at: Optional[str] = None


class SubmissionCreateRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000)


class GradeRequest(BaseModel):
    score: float = Field(..., ge=0, allow_inf_nan=False)
    feedback: Optional[str] = Field(None, max_length=1000)
