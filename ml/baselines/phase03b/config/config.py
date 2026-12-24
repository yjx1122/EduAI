"""集中配置：路径、随机种子与模型超参数。

所有路径均基于本文件位置推导（pathlib），不写死任何机器专属绝对路径，
因此同一套代码可以在 Linux 云端与 Windows 本地直接复用。
"""

import random
from pathlib import Path

SEED = 3407

ML_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = ML_DIR.parent
DATA_DIR = ML_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
ARTIFACTS_DIR = ML_DIR / "artifacts"
RESULTS_DIR = ML_DIR / "results"
FIGURES_DIR = RESULTS_DIR / "figures"
LOGS_DIR = RESULTS_DIR / "logs"

for _directory in (RAW_DIR, PROCESSED_DIR, ARTIFACTS_DIR, RESULTS_DIR, FIGURES_DIR, LOGS_DIR):
    _directory.mkdir(parents=True, exist_ok=True)

# 业务数据库（只读使用，训练数据从不写回）。
BUSINESS_DB = PROJECT_ROOT / "data" / "eduai.db"

DATA_SOURCE_TAG = "SYNTHETIC_EDUCATIONAL_DATA"

# ------------------------------------------------------------------ 模拟数据规模
N_SYNTHETIC_STUDENTS = 2000
N_SYNTHETIC_COURSES = 60
N_CATEGORIES = 6
MIN_COURSES_PER_STUDENT = 6
MAX_COURSES_PER_STUDENT = 12
COURSE_PERIOD_DAYS = 60          # 每门课程学习周期
PREDICT_CUTOFF_RATIO = 0.6       # 成绩预测统一时间截点（课程周期 60% 处）

# 模拟 ID 命名空间：与业务数据库的小整数 ID 不冲突。
SYNTHETIC_USER_ID_BASE = 900000
SYNTHETIC_COURSE_ID_BASE = 800000

# ------------------------------------------------------------------ NCF / NeuMF
GMF_EMBEDDING_DIM = 16
MLP_EMBEDDING_DIM = 32
NCF_HIDDEN_DIMS = (128, 64, 32)
NCF_DROPOUT = 0.2
NCF_LR = 0.001
NCF_BATCH_SIZE = 256
NCF_MAX_EPOCHS = 30
NEGATIVE_RATIO = 4
NCF_PATIENCE = 5
NCF_WEIGHT_DECAY = 0.0
HISTORY_WINDOW = 50             # 最近 50 条历史行为

# ------------------------------------------------------------------ MLP 成绩预测
MLP_INPUT_DIM = 6
MLP_HIDDEN_DIMS = (64, 32)
MLP_OUTPUT_DIM = 4
MLP_DROPOUT = 0.2
MLP_LR = 0.001
MLP_BATCH_SIZE = 128
MLP_MAX_EPOCHS = 50
MLP_PATIENCE = 5
MLP_WEIGHT_DECAY = 1e-3

GRADE_LEVELS = ("poor", "medium", "good", "excellent")  # 标签 0..3
GRADE_LEVEL_NAMES = {0: "差", 1: "中", 2: "良", 3: "优"}


def set_seed(seed: int = SEED) -> None:
    """统一设置 Python / NumPy / PyTorch / CUDA 随机种子。"""
    random.seed(seed)
    try:
        import numpy as np

        np.random.seed(seed)
    except ImportError:  # pragma: no cover - numpy 为必需依赖
        pass
    try:
        import torch

        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
    except ImportError:  # pragma: no cover - 推理/测试环境可能没有 torch
        pass


def select_device():
    """优先使用空闲 GPU，否则回退 CPU（多卡时选显存占用最低的一张）。"""
    import torch

    if not torch.cuda.is_available():
        return torch.device("cpu")
    try:
        free_memory = []
        for index in range(torch.cuda.device_count()):
            free, _total = torch.cuda.mem_get_info(index)
            free_memory.append((free, index))
        return torch.device("cuda:%d" % max(free_memory)[1])
    except Exception:  # pragma: no cover - 驱动异常时安全回退
        return torch.device("cuda:0")
