import logging
from typing import Any, Optional

from fastapi import HTTPException
from fastapi.responses import JSONResponse

logger = logging.getLogger("eduai")

# 业务错误码约定：40000 参数错误 / 40100 未认证 / 40300 无权限 /
# 40400 资源不存在 / 40900 数据冲突 / 42200 校验失败 / 50000 服务异常
ERROR_CODES = {
    400: 40000,
    401: 40100,
    403: 40300,
    404: 40400,
    409: 40900,
    422: 42200,
    500: 50000,
}


class AppError(Exception):
    def __init__(self, message: str, status_code: int = 400, code: Optional[int] = None) -> None:
        self.message = message
        self.status_code = status_code
        self.code = code if code is not None else ERROR_CODES.get(status_code, 40000)
        super().__init__(message)


def error_response(status_code: int, message: str, code: Optional[int] = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "code": code if code is not None else ERROR_CODES.get(status_code, status_code * 100),
            "message": message,
            "data": None,
        },
    )


def register_exception_handlers(app: Any) -> None:
    from fastapi.exceptions import RequestValidationError
    from starlette.exceptions import HTTPException as StarletteHTTPException

    @app.exception_handler(AppError)
    async def app_error_handler(request, exc: AppError):
        return error_response(exc.status_code, exc.message, exc.code)

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request, exc: StarletteHTTPException):
        message = exc.detail if isinstance(exc.detail, str) else "请求失败"
        if exc.status_code == 401:
            message = message or "未登录或登录已过期"
        elif exc.status_code == 403:
            message = message or "权限不足"
        elif exc.status_code == 404:
            message = message or "请求的资源不存在"
        return error_response(exc.status_code, message)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(p) for p in first.get("loc", []) if p != "body")
        detail = first.get("msg", "参数格式不正确")
        message = "参数校验失败：%s %s" % (field, detail) if field else "参数校验失败：%s" % detail
        return error_response(422, message)

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request, exc: Exception):
        logger.exception("Unhandled error on %s", request.url.path)
        return error_response(500, "服务器内部错误，请稍后重试")
