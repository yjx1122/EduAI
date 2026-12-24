from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_student
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services.prediction_service import predict_course_score

router = APIRouter(tags=["成绩预测"])


@router.get("/predictions/score", response_model=ApiResponse[dict])
def score_prediction(
    course_id: int = Query(..., ge=1),
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=predict_course_score(db, current_user, course_id))
