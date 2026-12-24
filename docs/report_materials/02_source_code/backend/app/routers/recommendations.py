from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_student
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services.recommendation_service import recommend_courses

router = APIRouter(tags=["智能推荐"])


@router.get("/recommendations", response_model=ApiResponse[dict])
def recommendations(
    top_k: int = Query(10, ge=1, le=20),
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=recommend_courses(db, current_user, top_k))
