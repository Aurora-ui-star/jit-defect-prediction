"""离线分析 worker：消费 QUEUED 任务并驱动状态流转（任务 3.11）。

设计依据见 `establish-jit-core-specs` 的 design D1：在线服务与离线分析通过数据库
解耦，用「数据库任务状态 + 独立进程轮询」替代消息队列。本模块就是这个独立进程。

职责边界：
- 只读写数据库与本地文件系统，不对外提供 HTTP 服务；
- 拾取 QUEUED 的仓库，克隆后调用 `run_ingestion` 落库并把状态推进到 DONE / FAILED；
- 不在本进程内做特征计算与模型训练（由后续离线流水线接管）。

用法::

    python -m app.offline.worker                # 常驻轮询
    python -m app.offline.worker --once         # 只跑一轮，便于调试与测试
    python -m app.offline.worker --interval 5   # 自定义轮询间隔（秒）
"""

from __future__ import annotations

import argparse
import logging
import shutil
import sys
import time
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models.repository import Repository, TaskStatus
from app.offline.ingest import CloneError, ParseResult, clone_repository, run_ingestion
from app.repositories import RepositoryRepo

logger = logging.getLogger("app.offline.worker")

#: 克隆下来的仓库放在哪（相对 backend/ 运行目录）。
DEFAULT_WORKSPACE = Path("var/repos")


def ensure_schema() -> None:
    """SQLite 本地库直接建表；MySQL 由 Alembic 负责，此处不越权。"""
    if engine.dialect.name == "sqlite":
        Base.metadata.create_all(bind=engine)
        logger.info("SQLite 本地库已确认表结构（%d 张）", len(Base.metadata.tables))


def repo_dir_for(workspace: Path, repository: Repository) -> Path:
    """给每个仓库分配一个稳定的克隆目录，重试时复用已克隆内容。"""
    return workspace / f"repo-{repository.id}"


def _mark_failed(session: Session, repository: Repository) -> None:
    """把任务置为 FAILED 并提交，供克隆失败等前置错误使用。"""
    repository.status = TaskStatus.FAILED.value
    session.commit()


def process_repository(
    session: Session,
    repository: Repository,
    *,
    workspace: Path = DEFAULT_WORKSPACE,
) -> ParseResult | None:
    """处理单个仓库：克隆 -> 解析落库 -> 状态推进。

    克隆失败置 FAILED 并返回 None；解析阶段的异常由 `run_ingestion` 自行置 FAILED
    后向上抛出，这里捕获并记录，避免一个仓库的失败拖垮整个 worker。
    """
    target = repo_dir_for(workspace, repository)
    try:
        clone_repository(repository.url, target)
    except CloneError as exc:
        logger.warning("仓库 #%s 克隆失败：%s", repository.id, exc)
        _mark_failed(session, repository)
        return None

    try:
        result = run_ingestion(session, repository, target)
    except Exception:
        # run_ingestion 已把状态置为 FAILED 并提交，这里只记录日志
        logger.exception("仓库 #%s 解析失败", repository.id)
        return None

    logger.info(
        "仓库 #%s 解析完成：%d/%d 条提交%s",
        repository.id,
        result.parsed,
        result.total_available,
        "（已按上限截断）" if result.truncated else "",
    )
    return result


def run_once(
    session: Session,
    *,
    workspace: Path = DEFAULT_WORKSPACE,
) -> int:
    """拾取并处理当前所有 QUEUED 任务，返回处理的仓库数。"""
    pending = RepositoryRepo(session).list_by_status(TaskStatus.QUEUED.value)
    if not pending:
        return 0

    logger.info("发现 %d 个排队任务", len(pending))
    handled = 0
    for repository in pending:
        process_repository(session, repository, workspace=workspace)
        handled += 1
    return handled


def main(argv: list[str] | None = None) -> int:
    """worker 入口：常驻轮询或单轮执行。"""
    parser = argparse.ArgumentParser(description="JIT 缺陷预测系统 —— 离线分析 worker")
    parser.add_argument("--once", action="store_true", help="只执行一轮后退出")
    parser.add_argument("--interval", type=float, default=2.0, help="轮询间隔秒数，默认 2")
    parser.add_argument("--workspace", type=Path, default=DEFAULT_WORKSPACE, help="仓库克隆目录")
    parser.add_argument("--clean", action="store_true", help="启动前清空克隆目录")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    settings = get_settings()
    ensure_schema()
    args.workspace.mkdir(parents=True, exist_ok=True)
    if args.clean and args.workspace.exists():
        shutil.rmtree(args.workspace, ignore_errors=True)
        args.workspace.mkdir(parents=True, exist_ok=True)

    logger.info(
        "worker 启动：database=%s, workspace=%s, interval=%ss, once=%s",
        settings.database_url,
        args.workspace,
        args.interval,
        args.once,
    )

    factory: sessionmaker[Session] = SessionLocal

    if args.once:
        with factory() as session:
            handled = run_once(session, workspace=args.workspace)
        logger.info("单轮执行结束，处理 %d 个任务", handled)
        return 0

    try:
        while True:
            with factory() as session:
                handled = run_once(session, workspace=args.workspace)
            # 没有任务时多睡一会，避免空转把 CPU 打满
            time.sleep(args.interval if handled else max(args.interval, 2.0))
    except KeyboardInterrupt:
        logger.info("收到中断信号，worker 退出")
        return 0


if __name__ == "__main__":
    sys.exit(main())
