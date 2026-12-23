"""按仓库串行化的轻量锁（P3）。

预测与清理都要动同一个仓库的 `prediction` 行：两个请求同时跑会出现「A 刚写进去、
B 的删除把它扫掉」。这里给每个仓库一把锁：

- MySQL：用 `GET_LOCK('jit:repo:<id>', timeout)` / `RELEASE_LOCK`，跨进程有效；
- 其它（SQLite 单测）：退化成进程内 `threading.Lock`，同一进程内同样互斥。

锁只在写预测/清理模型这种短事务里持有，不覆盖整个训练过程。
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text
from sqlalchemy.orm import Session

_LOCK_TIMEOUT_SECONDS = 10
_local_locks: dict[int, threading.Lock] = {}
_local_guard = threading.Lock()


def _local_lock(repository_id: int) -> threading.Lock:
    with _local_guard:
        lock = _local_locks.get(repository_id)
        if lock is None:
            lock = threading.Lock()
            _local_locks[repository_id] = lock
        return lock


def lock_name(repository_id: int) -> str:
    """MySQL 命名锁的名字；限制在 64 字符内。"""
    return f"jit:repo:{repository_id}"[:64]


@contextmanager
def repository_lock(session: Session, repository_id: int) -> Iterator[None]:
    """持有该仓库的写锁，退出时释放。"""
    dialect = session.get_bind().dialect.name
    if dialect == "mysql":
        name = lock_name(repository_id)
        # 命名锁绑定在具体连接上，必须用独立连接持有并在同一连接上释放。
        # 不能借用 session 的连接：业务代码提交/回滚后 Session 会把连接还回池，
        # 之后的 RELEASE_LOCK 可能执行在另一条连接上，锁就永久留在池里的旧连接上。
        engine = session.get_bind()
        lock_connection = engine.connect()
        try:
            acquired = lock_connection.execute(
                text("SELECT GET_LOCK(:name, :timeout)"),
                {"name": name, "timeout": _LOCK_TIMEOUT_SECONDS},
            ).scalar()
            if acquired != 1:
                raise TimeoutError(f"仓库 {repository_id} 正忙，请稍后重试")
            try:
                yield
            finally:
                try:
                    lock_connection.execute(text("SELECT RELEASE_LOCK(:name)"), {"name": name})
                finally:
                    lock_connection.close()
        except Exception:
            lock_connection.close()
            raise
        return

    lock = _local_lock(repository_id)
    if not lock.acquire(timeout=_LOCK_TIMEOUT_SECONDS):
        raise TimeoutError(f"仓库 {repository_id} 正忙，请稍后重试")
    try:
        yield
    finally:
        lock.release()
