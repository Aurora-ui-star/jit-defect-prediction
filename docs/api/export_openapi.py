"""(苏雪燕) 导出 OpenAPI 文档并截 Swagger UI 图。

用法：
    python docs/api/export_openapi.py

产物：
    docs/api/openapi.json
    docs/api/swagger.png（基于 docs/api/swagger.html 本地渲染）
"""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from test_support.server import running_server  # noqa: E402

OUT = Path(__file__).resolve().parent
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _screenshot() -> None:
    if not CHROME.is_file():
        print("未找到 Chrome，跳过截图")
        return
    port = _free_port()
    static = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "http.server",
            str(port),
            "--bind",
            "127.0.0.1",
            "--directory",
            str(OUT),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        time.sleep(1.5)
        subprocess.run(
            [
                str(CHROME),
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--window-size=1600,1400",
                "--virtual-time-budget=12000",
                f"--screenshot={OUT / 'swagger.png'}",
                f"http://127.0.0.1:{port}/swagger.html",
            ],
            check=False,
            capture_output=True,
        )
        print("Swagger 截图：", OUT / "swagger.png")
    finally:
        static.terminate()
        static.wait(timeout=10)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="openapi-", ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)
        with running_server(tmp_path / "api.db", tmp_path / "models") as base_url:
            spec = requests.get(f"{base_url}/openapi.json", timeout=10).json()
            (OUT / "openapi.json").write_text(
                json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print("OpenAPI 端点数量：", len(spec.get("paths", {})))
    _screenshot()


if __name__ == "__main__":
    main()
