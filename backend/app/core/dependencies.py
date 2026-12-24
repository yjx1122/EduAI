from typing import Callable, Optional

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.security import decode_access_token
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise AppError("未登录或登录已过期", 401)
    payload = decode_access_token(credentials.credentials)
    if not payload or "sub" not in payload:
        raise AppError("登录状态无效，请重新登录", 401)
    user = db.get(User, int(payload["sub"]))
    if user is None:
        raise AppError("用户不存在，请重新登录", 401)
    if user.status != "active":
        raise AppError("账号已被禁用，请联系管理员", 403)
    # 密码重置等操作会递增 token_version，旧令牌随之失效。
    if int(payload.get("ver", 0)) != int(user.token_version or 0):
        raise AppError("登录状态已失效，请重新登录", 401)
    return user


def require_roles(*roles: str) -> Callable[..., User]:
    def _guard(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise AppError("权限不足，无法访问该功能", 403)
        return current_user

    return _guard


require_student = require_roles("student")
require_teacher = require_roles("teacher")
require_admin = require_roles("admin")
