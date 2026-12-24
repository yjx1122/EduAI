"""M7 提交记录与批改路由。"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_teacher
from app.models.user import User
from app.schemas.assignment import GradeRequest
from app.schemas.common import ApiResponse
from app.services import submission_service

router = APIRouter(tags=["作业批改"])


@router.post("/teacher/submissions/{submission_id}/grade", response_model=ApiResponse[dict])
def grade_submission(
    submission_id: int,
    payload: GradeRequest,
    current_user: User = Depends(require_teacher),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=submission_service.grade_submission(
        db, current_user, submission_id, payload.score, payload.feedback))
