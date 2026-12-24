from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_student
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.course import ChapterContentOut, CompleteResult, LearningEventRequest, LearningEventResult
from app.services.learning_service import complete_chapter, get_chapter_content, record_learning_event

router = APIRouter(prefix="/learning", tags=["在线学习"])


@router.get(
    "/courses/{course_id}/chapters/{chapter_id}",
    response_model=ApiResponse[ChapterContentOut],
)
def chapter_content(
    course_id: int,
    chapter_id: int,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=get_chapter_content(db, current_user, course_id, chapter_id))


@router.post("/chapters/{chapter_id}/complete", response_model=ApiResponse[CompleteResult])
def mark_complete(
    chapter_id: int,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=complete_chapter(db, current_user, chapter_id))


@router.post("/events", response_model=ApiResponse[LearningEventResult])
def learning_event(
    payload: LearningEventRequest,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=record_learning_event(db, current_user, payload))
