"""后端模型运行时：进程内只加载一次，统一 CPU 推理。

模型产物缺失或加载失败都不会影响原有课程学习功能，
健康检查会返回真实加载状态。
"""

import logging
from typing import Optional

from ml.inference.model_manager import ModelManager, get_model_manager

logger = logging.getLogger("eduai.model_runtime")

_manager: Optional[ModelManager] = None


def get_backend_model_manager() -> ModelManager:
    global _manager
    if _manager is None:
        # 默认 CPU 推理：在线接口只需低延迟小批量前向，且不占用其他科研任务的 GPU。
        _manager = get_model_manager(device="cpu")
    return _manager


def set_backend_model_manager(manager: Optional[ModelManager]) -> None:
    """供测试注入或重置。"""
    global _manager
    _manager = manager


def model_status_payload() -> dict:
    manager = get_backend_model_manager()
    return manager.status()
