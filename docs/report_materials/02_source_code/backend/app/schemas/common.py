from typing import Generic, Optional, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    code: int = 0
    message: str = "success"
    data: Optional[T] = None


class PageResult(BaseModel, Generic[T]):
    items: list = []
    total: int = 0
    page: int = 1
    page_size: int = 12
