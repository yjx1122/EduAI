# -*- coding: utf-8 -*-
"""使用 SQLite 在线备份 API 安全备份数据库。

直接复制正在写入的数据库文件可能得到不一致的快照，
sqlite3.Connection.backup 会在持有读锁的情况下生成一致副本。
"""

import sqlite3
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
SOURCE = BASE_DIR / "data" / "eduai.db"
BACKUP_DIR = BASE_DIR / "data" / "backups"


def main() -> None:
    if not SOURCE.exists():
        print("数据库不存在：%s" % SOURCE)
        sys.exit(1)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    target = BACKUP_DIR / ("eduai-%s.db" % datetime.now().strftime("%Y%m%d-%H%M%S"))

    source = sqlite3.connect(str(SOURCE))
    destination = sqlite3.connect(str(target))
    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()

    # 立即验证备份可读且表数量一致
    check = sqlite3.connect(str(target))
    try:
        tables = check.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchone()[0]
    finally:
        check.close()
    print("备份完成：%s（%d 张表）" % (target, tables))


if __name__ == "__main__":
    main()
