from typing import List, Optional

from pydantic import BaseModel, Field


class GradeUpsertRequest(BaseModel):
    student_id: int = Field(..., ge=1)
    course_id: int = Field(..., ge=1)
    usual_score: Optional[float] = Field(None, ge=0, le=100, allow_inf_nan=False)
    final_score: Optional[float] = Field(None, ge=0, le=100, allow_inf_nan=False)


class GradePublishRequest(BaseModel):
    student_id: int = Field(..., ge=1)
    course_id: int = Field(..., ge=1)


class GradeItem(BaseModel):
    id: int
    student_id: int
    student_name: str
    course_id: int
    course_title: str
    usual_score: Optional[float] = None
    final_score: Optional[float] = None
    total_score: Optional[float] = None
    grade_level: Optional[str] = None
    grade_level_label: Optional[str] = None
    published: bool = False
    published_at: Optional[str] = None
    assignment_average: Optional[float] = None


class CourseGradeStatistics(BaseModel):
    course_id: int
    course_title: str
    student_count: int
    published_count: int
    average: Optional[float] = None
    highest: Optional[float] = None
    lowest: Optional[float] = None
    pass_rate: Optional[float] = None
    distribution: dict


class MyGradeItem(BaseModel):
    course_id: int
    course_title: str
    usual_score: Optional[float] = None
    final_score: Optional[float] = None
    total_score: Optional[float] = None
    grade_level: Optional[str] = None
    grade_level_label: Optional[str] = None
    published_at: Optional[str] = None


class GradeListData(BaseModel):
    items: List[GradeItem]
    statistics: CourseGradeStatistics
