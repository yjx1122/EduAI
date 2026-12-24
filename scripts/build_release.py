# -*- coding: utf-8 -*-
"""构建最终交付包 release/EduAI_Final/（只操作 release 暂存目录，不改动原项目资产）。

- 复制完整前后端源码、ML 推理代码与模型产物、数据库、文档、脚本。
- 排除 venv、node_modules、缓存、历史备份、训练用大规模模拟数据。
- 保留前端生产构建产物 frontend/dist，便于现场直接部署。
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "release" / "EduAI_Final"

EXCLUDE_DIRS = {
    "__pycache__", ".pytest_cache", "node_modules", ".venv", ".venv_linux", ".cache",
    ".git", ".idea", ".vscode", ".run", ".pytest_cache",
}
EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".log"}
EXCLUDE_NAMES = {".coverage", ".jwt_secret", ".DS_Store", "Thumbs.db"}

TOP_LEVEL_ITEMS = [
    "backend", "frontend", "ml", "data", "docs", "scripts", "release/README_RELEASE.md",
    "README.md", ".env.example", "setup.bat", "start.bat", "stop.bat",
    "setup.sh", "start.sh", "stop.sh", "train.sh",
]

# ml 目录下不随交付包分发的训练数据（可由 ml/run_training.py 重新生成）。
ML_SKIP = {"data/raw", "data/processed", "data/generated_v2"}
# 不打包历史数据库备份（原项目仍保留）。
SKIP_RELPATHS = {"data/backups", "frontend/dist/.vite"}


def should_skip(path: Path, is_ml: bool) -> bool:
    if path.name in EXCLUDE_DIRS or path.name in EXCLUDE_NAMES:
        return True
    if path.suffix in EXCLUDE_SUFFIXES:
        return True
    rel = path.relative_to(ROOT).as_posix()
    for skip in SKIP_RELPATHS:
        if rel == skip or rel.startswith(skip + "/"):
            return True
    if is_ml:
        rel = path.relative_to(ROOT / "ml").as_posix()
        for skip in ML_SKIP:
            if rel == skip or rel.startswith(skip + "/"):
                return True
    return False


def copy_tree(src: Path, dst: Path, is_ml: bool = False) -> None:
    for item in src.iterdir():
        if should_skip(item, is_ml):
            continue
        target = dst / item.name
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            copy_tree(item, target, is_ml)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)


def main() -> int:
    if RELEASE.exists():
        shutil.rmtree(RELEASE)
    RELEASE.mkdir(parents=True)

    for item in TOP_LEVEL_ITEMS:
        src = ROOT / item
        if not src.exists():
            print("skip missing:", item)
            continue
        if src.is_dir():
            dst = RELEASE / item
            dst.mkdir(parents=True, exist_ok=True)
            copy_tree(src, dst, is_ml=(item == "ml"))
        else:
            dst = RELEASE / src.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    print("release staged at", RELEASE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
