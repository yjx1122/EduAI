"""建立 Phase 03A 基线快照（幂等）。

- 复制模型产物、指标、训练历史与关键配置到 ml/baselines/phase03a/
- 记录关键文件 SHA256
- 使用 SQLite Backup API 对业务数据库做一致性备份到 data/backups/
不复制大型训练数据集。
"""

import hashlib
import json
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from ml.config import ARTIFACTS_DIR, BUSINESS_DB, PROJECT_ROOT, RESULTS_DIR

BASELINE_DIR = Path(__file__).resolve().parent / "phase03a"
BACKUP_DIR = PROJECT_ROOT / "data" / "backups"

ARTIFACT_FILES = ["ncf_best.pth", "mlp_best.pth", "id_mapping.json", "feature_schema.json",
                 "scaler.json", "model_config.json"]
RESULT_FILES = ["ncf_metrics.json", "mlp_metrics.json", "ncf_history.csv", "mlp_history.csv",
                "inference_benchmark.json"]
SPLIT_FILES = [PROJECT_ROOT / "ml" / "data" / "processed" / "mlp_meta.json"]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    (BASELINE_DIR / "artifacts").mkdir(parents=True, exist_ok=True)
    (BASELINE_DIR / "results").mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    manifest = {"created_at": datetime.now().isoformat(timespec="seconds"), "files": {}}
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
    for source in SPLIT_FILES:
        if source.exists():
            manifest["files"][str(source.relative_to(PROJECT_ROOT))] = sha256(source)

    # SQLite Backup API：一致性备份，不覆盖已有备份。
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    db_backup = BACKUP_DIR / ("eduai_phase03a_%s.db" % stamp)
    if not db_backup.exists():
        source_connection = sqlite3.connect(str(BUSINESS_DB))
        target_connection = sqlite3.connect(str(db_backup))
        try:
            source_connection.backup(target_connection)
        finally:
            target_connection.close()
            source_connection.close()
    manifest["database_backup"] = str(db_backup.relative_to(PROJECT_ROOT))

    (BASELINE_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("baseline files:", len(manifest["files"]))
    print("database backup:", manifest["database_backup"])


if __name__ == "__main__":
    main()
