# -*- coding: utf-8 -*-
"""清理端到端联调产生的临时数据。

保留：
- 原演示账号与课程。
- 经过验证的演示课程「Python实战入门——EduAI联调测试」及其章节。

删除：
- 该课程上由测试学生产生的学习进度与学习日志（保留选课关系和章节内容）。
"""

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR / "backend"))

from app.core.database import SessionLocal  # noqa: E402
from app.models.course import Chapter, Course  # noqa: E402
from app.models.learning import LearningLog, LearningProgress  # noqa: E402

KEEP_TITLE = "Python实战入门——EduAI联调测试"

db = SessionLocal()
try:
    course = db.query(Course).filter(Course.title == KEEP_TITLE).first()
    if course is None:
        print("未找到联调课程，无需清理")
    else:
        chapter_ids = [c.id for c in db.query(Chapter.id).filter(Chapter.course_id == course.id).all()]
        logs = (
            db.query(LearningLog)
            .filter(LearningLog.course_id == course.id, LearningLog.event_id.isnot(None))
            .delete(synchronize_session=False)
        )
        completion_logs = (
            db.query(LearningLog)
            .filter(LearningLog.course_id == course.id, LearningLog.action_type == "complete_chapter")
            .delete(synchronize_session=False)
        )
        logs += completion_logs
        progress = (
            db.query(LearningProgress)
            .filter(LearningProgress.chapter_id.in_(chapter_ids) if chapter_ids else False)
            .delete(synchronize_session=False)
        )
        db.commit()
        print("已清理联调课程的测试学习记录：logs=%d progress=%d（课程 %d 保留）" % (logs, progress, course.id))
finally:
    db.close()
