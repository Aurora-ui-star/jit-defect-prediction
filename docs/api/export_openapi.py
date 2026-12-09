"""(苏雪燕) 导出 OpenAPI 文档并截 Swagger UI 图。

用法：
    python docs/api/export_openapi.py

产物：
    docs/api/openapi.json
    docs/api/swagger.png
"""

from __future__ import annotations

import json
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
            if CHROME.is_file():
                time.sleep(0.5)
                subprocess.run(
                    [
                        str(CHROME),
                        "--headless=new",
                        "--disable-gpu",
                        "--hide-scrollbars",
                        "--window-size=1600,1200",
                        f"--screenshot={OUT / 'swagger.png'}",
                        f"{base_url}/docs",
                    ],
                    check=False,
                    capture_output=True,
                )
                print("Swagger 截图：", OUT / "swagger.png")
            else:
                print("未找到 Chrome，跳过截图")


if __name__ == "__main__":
    main()
