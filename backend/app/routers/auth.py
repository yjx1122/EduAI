from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.exceptions import AppError
from app.core.security import create_access_token, verify_password
from app.models.user import User
from app.schemas.auth import LoginData, LoginRequest, UserPublic
from app.schemas.common import ApiResponse

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/login", response_model=ApiResponse[LoginData])
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == payload.username.strip()).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise AppError("用户名或密码错误", 401)
    if user.status != "active":
        raise AppError("账号已被禁用，请联系管理员", 403)

    user.last_login_at = datetime.now()
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.role, user.username, user.token_version or 0)
    return ApiResponse(
        data=LoginData(
            access_token=token["access_token"],
            token_type="bearer",
            expires_in=token["expires_in"],
            user=UserPublic.model_validate(user),
        )
    )


@router.get("/me", response_model=ApiResponse[UserPublic])
def get_me(current_user: User = Depends(get_current_user)):
    return ApiResponse(data=UserPublic.model_validate(current_user))
