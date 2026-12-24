# -*- coding: utf-8 -*-
"""打印 SQLite 数据库中每张表的记录数，用于开发前后对比。"""

import sqlite3
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
db_path = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE_DIR / "data" / "eduai.db"

conn = sqlite3.connect(str(db_path))
cur = conn.cursor()
tables = [
    row[0]
    for row in cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )
]
for table in tables:
    count = cur.execute("SELECT COUNT(*) FROM %s" % table).fetchone()[0]
    print("%-22s %s" % (table, count))
conn.close()
