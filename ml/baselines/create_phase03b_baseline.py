"""建立 Phase 03B 基线快照（幂等，Phase 03C 开始时执行一次）。

冻结内容：
1. 当前 MLP / NeuMF 最佳权重
2. 模型结构配置、ID 映射、scaler 标准化参数、特征定义
3. 原始训练配置、数据生成配置
4. 原始评估结果、训练历史、数据划分指纹
5. 关键文件 SHA256
并使用 SQLite Backup API 对业务数据库做一致性备份（不覆盖现有备份）。
"""

import hashlib
import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

import numpy as np

from ml.config import ARTIFACTS_DIR, BUSINESS_DB, PROCESSED_DIR, PROJECT_ROOT, RESULTS_DIR

BASELINE_DIR = Path(__file__).resolve().parent / "phase03b"
BACKUP_DIR = PROJECT_ROOT / "data" / "backups"

ARTIFACT_FILES = ["ncf_best.pth", "mlp_best.pth", "id_mapping.json", "feature_schema.json",
                 "scaler.json", "model_config.json"]
RESULT_FILES = ["ncf_metrics.json", "mlp_metrics.json", "ncf_history.csv", "mlp_history.csv",
                "inference_benchmark.json"]
PHASE03B_RESULT_FILES = ["mlp_experiments.json", "mlp_diagnosis.json", "mlp_diagnosis.md",
                        "confirmation_set_manifest.json", "mlp_best_phase03a_backup.pth"]
CONFIG_FILES = [PROJECT_ROOT / "ml" / "config.py",
                PROJECT_ROOT / "ml" / "data" / "generate_demo_data.py",
                PROJECT_ROOT / "ml" / "data" / "feature_engineering.py",
                PROJECT_ROOT / "ml" / "data" / "prepare_dataset.py"]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def split_fingerprint() -> dict:
    data = np.load(PROCESSED_DIR / "mlp_dataset.npz")
    fingerprint = {}
    for name in ("train", "val", "test"):
        ids = np.sort(data["student_ids"][data[name]].astype(np.int64))
        fingerprint[name] = {"n": int(ids.size), "sha256": hashlib.sha256(ids.tobytes()).hexdigest()}
    fingerprint["X_sha256"] = hashlib.sha256(np.nan_to_num(data["X"]).tobytes()).hexdigest()
    fingerprint["y_sha256"] = hashlib.sha256(data["y"].tobytes()).hexdigest()
    return fingerprint


def main() -> None:
    (BASELINE_DIR / "artifacts").mkdir(parents=True, exist_ok=True)
    (BASELINE_DIR / "results").mkdir(parents=True, exist_ok=True)
    (BASELINE_DIR / "config").mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    manifest = {"created_at": datetime.now().isoformat(timespec="seconds"),
                "description": "Phase 03B baseline frozen at start of Phase 03C", "files": {}}
    for name in ARTIFACT_FILES:
        source = ARTIFACTS_DIR / name
        if source.exists():
            target = BASELINE_DIR / "artifacts" / name
            if not target.exists():
                shutil.copy2(source, target)
            manifest["files"][str(target.relative_to(PROJECT_ROOT))] = sha256(target)
    for name in RESULT_FILES:
        source = RESULTS_DIR / name
        if source.exists():
            target = BASELINE_DIR / "results" / name
            if not target.exists():
                shutil.copy2(source, target)
            manifest["files"][str(target.relative_to(PROJECT_ROOT))] = sha256(target)
    for name in PHASE03B_RESULT_FILES:
        source = RESULTS_DIR / "phase03b" / name
        if source.exists():
            target = BASELINE_DIR / "results" / name
            if not target.exists():
                shutil.copy2(source, target)
            manifest["files"][str(target.relative_to(PROJECT_ROOT))] = sha256(target)
    for source in CONFIG_FILES:
        if source.exists():
            target = BASELINE_DIR / "config" / source.name
            if not target.exists():
                shutil.copy2(source, target)
            manifest["files"][str(target.relative_to(PROJECT_ROOT))] = sha256(target)
    meta_path = PROCESSED_DIR / "mlp_meta.json"
    if meta_path.exists():
        manifest["files"][str(meta_path.relative_to(PROJECT_ROOT))] = sha256(meta_path)

    manifest["split_fingerprint"] = split_fingerprint()

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    db_backup = BACKUP_DIR / ("eduai_phase03b_%s.db" % stamp)
    if not db_backup.exists():
        source_connection = sqlite3.connect(str(BUSINESS_DB))
        target_connection = sqlite3.connect(str(db_backup))
        try:
            source_connection.backup(target_connection)
        finally:
            target_connection.close()
            source_connection.close()
    manifest["database_backup"] = str(db_backup.relative_to(PROJECT_ROOT))
    manifest["database_backup_sha256"] = sha256(db_backup)

    (BASELINE_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("baseline files:", len(manifest["files"]))
    print("database backup:", manifest["database_backup"])


if __name__ == "__main__":
    main()
