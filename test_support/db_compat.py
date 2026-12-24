"""集成测试的数据库连接适配。

集成用例早期假设后端使用 ``backend/var/jit_it.db``（SQLite）。真实部署
可能使用 MySQL（由 ``JIT_DATABASE_URL`` 指定，配置在 ``backend/.env``）。
本模块提供与 ``sqlite3.Connection`` 兼容的极简接口，使测试里的
``?`` 占位 SQL 在两种数据库上都能执行。
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND_ENV = ROOT / "backend" / ".env"


def database_url() -> str:
    """读取后端数据库连接串：环境变量优先，其次 backend/.env。"""
    value = os.environ.get("JIT_DATABASE_URL")
    if value:
        return value
    if BACKEND_ENV.is_file():
        for raw in BACKEND_ENV.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if line.startswith("JIT_DATABASE_URL="):
                url = line.split("=", 1)[1].strip().strip('"').strip("'")
                if url:
                    return url
    return ""


class _MysqlCursor:
    def __init__(self, cursor):
        self._cursor = cursor

    def fetchone(self):
        return self._cursor.fetchone()

    def fetchall(self):
        return self._cursor.fetchall()

    @property
    def lastrowid(self):
        return self._cursor.lastrowid


class _MysqlConnection:
    def __init__(self, url: str) -> None:
        import pymysql
        from sqlalchemy.engine import make_url

        parsed = make_url(url)
        self._conn = pymysql.connect(
            host=parsed.host or "127.0.0.1",
            port=int(parsed.port or 3306),
            user=parsed.username,
            password=parsed.password,
            database=parsed.database,
            charset="utf8mb4",
        )

    def execute(self, sql: str, params=()):
        cursor = self._conn.cursor()
        query = sql.replace("?", "%s")
        if params:
            cursor.execute(query, params)
        else:
            # 没有参数时不走 pymysql 的 % 格式化，避免 LIKE 'cmp-%-expert'
            # 里的字面量 % 被当成格式占位符报 ProgrammingError。
            cursor.execute(query)
        return _MysqlCursor(cursor)

    def commit(self) -> None:
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()


def connect_db(sqlite_path: str = ""):
    """连接测试数据库。

    - ``sqlite_path`` 文件存在时使用 SQLite（适配隔离测试库）；
    - 否则若配置了 MySQL 连接串则使用 MySQL；
    - 都没有时退回 sqlite3，保持原行为。
    """
    path = Path(sqlite_path) if sqlite_path else None
    url = database_url()
    if url.startswith("mysql") and (path is None or not path.is_file()):
        return _MysqlConnection(url)
    return sqlite3.connect(str(path) if path else ":memory:")
