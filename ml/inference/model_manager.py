"""统一加载 / 管理 NeuMF 与 ScoreMLP 两个模型。

原则：
- 应用启动时只加载一次，绝不在启动时训练。
- 两个模型独立管理：NCF 加载失败不影响 MLP，反之亦然。
- 权重以 state_dict 保存，加载使用 map_location 支持 GPU 训练、CPU 推理。
- 加载后执行一次真实冒烟前向，不能只凭权重文件存在就宣称已加载。
"""

import json
import logging
from pathlib import Path
from typing import Dict, Optional

import torch

from ml.config import ARTIFACTS_DIR, MLP_DROPOUT, MLP_HIDDEN_DIMS, MLP_INPUT_DIM, MLP_OUTPUT_DIM
from ml.models.neumf import NeuMF
from ml.models.score_mlp import ScoreMLP

logger = logging.getLogger("eduai.models")

STATUS_LOADED = "loaded"
STATUS_MISSING = "not_found"
STATUS_FAILED = "load_failed"


class _ModelSlot:
    """单个模型的加载状态与元信息。"""

    def __init__(self, name: str) -> None:
        self.name = name
        self.status = STATUS_MISSING
        self.model = None
        self.version = None
        self.device = "cpu"
        self.error: Optional[str] = None
        self.metadata: Dict = {}

    def to_dict(self) -> Dict:
        return {
            "name": self.name, "status": self.status, "version": self.version,
            "device": self.device, "error": self.error,
        }


class ModelManager:
    def __init__(self, artifacts_dir: Path = None, device: str = "cpu") -> None:
        self.artifacts_dir = Path(artifacts_dir) if artifacts_dir else ARTIFACTS_DIR
        self.device = torch.device(device if device else "cpu")
        self.ncf = _ModelSlot("ncf_recommendation")
        self.mlp = _ModelSlot("mlp_grade_prediction")
        self.mapping: Dict = {}
        self.feature_schema: Dict = {}
        self.scaler: Dict = {}
        self.config: Dict = {}
        self._loaded = False

    # ------------------------------------------------------------------ 加载
    def load_all(self) -> "ModelManager":
        if self._loaded:
            return self
        self._load_metadata()
        self._load_ncf()
        self._load_mlp()
        self._loaded = True
        logger.info("model manager ready: ncf=%s mlp=%s", self.ncf.status, self.mlp.status)
        return self

    def reload(self) -> "ModelManager":
        self._loaded = False
        self.ncf = _ModelSlot("ncf_recommendation")
        self.mlp = _ModelSlot("mlp_grade_prediction")
        return self.load_all()

    def _read_json(self, name: str) -> Dict:
        path = self.artifacts_dir / name
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    def _load_metadata(self) -> None:
        self.mapping = self._read_json("id_mapping.json")
        self.feature_schema = self._read_json("feature_schema.json")
        self.scaler = self._read_json("scaler.json")
        self.config = self._read_json("model_config.json")

    def _load_ncf(self) -> None:
        slot = self.ncf
        try:
            cfg = self.config.get("ncf", {})
            weight = self.artifacts_dir / "ncf_best.pth"
            if not weight.exists() or not cfg:
                slot.error = "权重或模型配置缺失"
                return
            model = NeuMF(
                n_users=int(cfg["n_users"]), n_items=int(cfg["n_items"]),
                history_dim=int(cfg["history_dim"]), gmf_dim=int(cfg["gmf_dim"]),
                mlp_dim=int(cfg["mlp_dim"]), hidden_dims=tuple(cfg["hidden_dims"]),
                dropout=float(cfg["dropout"]),
            )
            state = torch.load(weight, map_location="cpu", weights_only=True)
            model.load_state_dict(state)
            model.eval().to(self.device)
            # 冒烟推理：校验结构与特征维度。
            history_dim = int(cfg["history_dim"])
            with torch.inference_mode():
                probe = model(
                    torch.zeros(2, dtype=torch.long, device=self.device),
                    torch.zeros(2, dtype=torch.long, device=self.device),
                    torch.zeros(2, history_dim, device=self.device),
                )
            if probe.shape != (2,):
                raise RuntimeError("NCF 冒烟推理输出维度异常: %s" % (tuple(probe.shape),))
            if len(self.mapping.get("user_id_to_index", {})) != int(cfg["n_users"]):
                raise RuntimeError("NCF 用户 ID 映射与模型维度不一致")
            if len(self.mapping.get("course_id_to_index", {})) != int(cfg["n_items"]):
                raise RuntimeError("NCF 课程 ID 映射与模型维度不一致")
            slot.model, slot.status = model, STATUS_LOADED
            slot.version = cfg.get("version")
            slot.device = str(self.device)
            slot.metadata = cfg
        except Exception as error:  # 独立失败，不影响 MLP
            logger.exception("加载 NCF 失败")
            slot.status, slot.error, slot.model = STATUS_FAILED, str(error), None

    def _load_mlp(self) -> None:
        slot = self.mlp
        try:
            cfg = self.config.get("mlp", {})
            weight = self.artifacts_dir / "mlp_best.pth"
            if not weight.exists() or not cfg:
                slot.error = "权重或模型配置缺失"
                return
            model = ScoreMLP(MLP_INPUT_DIM, tuple(cfg.get("hidden_dims", MLP_HIDDEN_DIMS)),
                             MLP_OUTPUT_DIM, float(cfg.get("dropout", MLP_DROPOUT)))
            state = torch.load(weight, map_location="cpu", weights_only=True)
            model.load_state_dict(state)
            model.eval().to(self.device)
            with torch.inference_mode():
                probe = model(torch.zeros(2, MLP_INPUT_DIM, device=self.device))
            if probe.shape != (2, MLP_OUTPUT_DIM):
                raise RuntimeError("MLP 冒烟推理输出维度异常: %s" % (tuple(probe.shape),))
            if len(self.scaler.get("mean", [])) != MLP_INPUT_DIM:
                raise RuntimeError("标准化参数维度与模型输入不一致")
            slot.model, slot.status = model, STATUS_LOADED
            slot.version = cfg.get("version")
            slot.device = str(self.device)
            slot.metadata = cfg
        except Exception as error:
            logger.exception("加载 MLP 失败")
            slot.status, slot.error, slot.model = STATUS_FAILED, str(error), None

    # ------------------------------------------------------------------ 状态
    @property
    def ncf_ready(self) -> bool:
        return self.ncf.status == STATUS_LOADED

    @property
    def mlp_ready(self) -> bool:
        return self.mlp.status == STATUS_LOADED

    def status(self) -> Dict:
        return {
            "device": str(self.device),
            "ncf_recommendation": self.ncf.to_dict(),
            "mlp_grade_prediction": self.mlp.to_dict(),
        }


_manager: Optional[ModelManager] = None


def get_model_manager(artifacts_dir: Path = None, device: str = None) -> ModelManager:
    """进程内单例：默认 CPU 推理，可通过参数指定设备（主要用于测试隔离）。"""
    global _manager
    if _manager is None or artifacts_dir is not None or device is not None:
        manager = ModelManager(artifacts_dir=artifacts_dir, device=device or "cpu").load_all()
        if artifacts_dir is None and device is None:
            _manager = manager
        return manager
    return _manager


def reset_model_manager() -> None:
    """仅供测试：清空单例。"""
    global _manager
    _manager = None
