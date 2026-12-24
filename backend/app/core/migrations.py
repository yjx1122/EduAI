"""轻量级、可重复执行的非破坏性数据库迁移。

项目使用 SQLite 本地演示数据库，不引入 Alembic。
这里只做 ALTER TABLE ADD COLUMN / CREATE INDEX IF NOT EXISTS 这类安全操作，
不会删除表、列或已有数据，重复执行也是幂等的。
"""

import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

logger = logging.getLogger("eduai.migration")


def _columns(engine: Engine, table: str) -> set:
    return {column["name"] for column in inspect(engine).get_columns(table)}


def _add_column(engine: Engine, table: str, column: str, ddl: str) -> bool:
    if column in _columns(engine, table):
        return False
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE %s ADD COLUMN %s %s" % (table, column, ddl)))
    logger.info("migration: added column %s.%s", table, column)
    return True


def run_migrations(engine: Engine) -> None:
    tables = set(inspect(engine).get_table_names())
    if "users" not in tables:
        return

    # 密码重置后让旧的 JWT 失效：令牌中携带签发时的 token_version。
    _add_column(engine, "users", "token_version", "INTEGER NOT NULL DEFAULT 0")

    if "learning_logs" in tables:
        # 学习事件幂等字段。历史日志允许为空。
        _add_column(engine, "learning_logs", "event_id", "VARCHAR(64)")
        _add_column(engine, "learning_logs", "started_at", "DATETIME")
        _add_column(engine, "learning_logs", "ended_at", "DATETIME")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_learning_logs_event_id "
                    "ON learning_logs (event_id)"
                )
            )
            connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_learning_logs_student_created "
                    "ON learning_logs (student_id, created_at)"
                )
            )
