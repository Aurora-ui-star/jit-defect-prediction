"""集成/系统测试共用的临时后端环境。

- 每个测试会话使用独立的 SQLite 数据库与模型目录，不污染演示库；
- 通过真实 uvicorn 进程提供 HTTP 服务，测试用 requests 调用；
- 种子数据直接写库（作为前置条件），业务断言全部走 REST 接口。
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import requests

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

SECRET = "integration-test-secret-key"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def server_env(db_path: Path, models_dir: Path) -> dict[str, str]:
    env = os.environ.copy()
    # timeout=30：并发写时 SQLite 等待锁释放，而不是立刻抛 database is locked
    env["JIT_DATABASE_URL"] = f"sqlite+pysqlite:///{db_path.as_posix()}?timeout=30"
    env["JIT_MODELS_DIR"] = str(models_dir)
    env["JIT_SECRET_KEY"] = SECRET
    env["JIT_CLEANUP_ORPHANS_ON_START"] = "false"
    return env


def migrate(env: dict[str, str]) -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


def wait_healthy(base_url: str, timeout: float = 60.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            response = requests.get(f"{base_url}/api/v1/health", timeout=1)
            if response.status_code == 200:
                return
        except requests.RequestException:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"后端未在 {timeout}s 内就绪：{base_url}")


@contextmanager
def running_server(db_path: Path, models_dir: Path) -> Iterator[str]:
    """启动一个独立 uvicorn，退出上下文时终止。"""
    models_dir.mkdir(parents=True, exist_ok=True)
    env = server_env(db_path, models_dir)
    migrate(env)
    port = free_port()
    log_path = models_dir.parent / "server.log"
    log_file = log_path.open("wb")
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=BACKEND,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        wait_healthy(base_url)
        yield base_url
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        log_file.close()


def db_factory(db_path: Path):
    """测试进程内直接写种子数据用的 session 工厂。"""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(f"sqlite+pysqlite:///{db_path.as_posix()}")
    return sessionmaker(bind=engine, expire_on_commit=False)


def register_and_login(base_url: str, username: str | None = None) -> tuple[str, dict[str, str]]:
    """注册（已存在则登录）并返回 token 与鉴权头。"""
    import uuid

    name = username or f"it_user_{uuid.uuid4().hex[:8]}"
    password = "IntegrationTest123"
    requests.post(
        f"{base_url}/api/v1/auth/register",
        json={"username": name, "password": password},
        timeout=5,
    )
    response = requests.post(
        f"{base_url}/api/v1/auth/login",
        json={"username": name, "password": password},
        timeout=5,
    )
    response.raise_for_status()
    token = response.json()["data"]["token"]
    return name, {"Authorization": f"Bearer {token}"}


def current_user_id(base_url: str, headers: dict[str, str]) -> int:
    """取当前登录账号 id；种子数据写 owner_id 时需要。"""
    response = requests.get(f"{base_url}/api/v1/auth/me", headers=headers, timeout=5)
    response.raise_for_status()
    return int(response.json()["data"]["id"])
