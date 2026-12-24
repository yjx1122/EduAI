# -*- coding: utf-8 -*-
"""检查章节内容长度，识别空白或占位章节（只读，不修改数据）。"""

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR / "backend"))

from app.core.database import SessionLocal  # noqa: E402
from app.models.course import Chapter, Course  # noqa: E402

SHORT_LIMIT = 220

db = SessionLocal()
rows = (
    db.query(Course.title, Chapter.id, Chapter.title, Chapter.content)
    .join(Chapter, Chapter.course_id == Course.id)
    .order_by(Course.id, Chapter.sort_order)
    .all()
)
short = [(c, cid, t, len((content or "").strip())) for c, cid, t, content in rows if len((content or "").strip()) < SHORT_LIMIT]
print("chapters total:", len(rows))
print("short/placeholder (<%d chars):" % SHORT_LIMIT, len(short))
for course, cid, title, length in short:
    print("  %-16s %-5s %-30s %s" % (course[:16], cid, title[:30], length))
lens = sorted(len((content or "").strip()) for _, _, _, content in rows)
print("min/median/max length:", lens[0], lens[len(lens) // 2], lens[-1])
db.close()
