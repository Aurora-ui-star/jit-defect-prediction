"""把构建好的前端 dist 跑起来，并把 /api 反代到指定后端。

用于兼容性测试：不需要 npm install，也不依赖 vite。
用法：python serve_dist.py [端口] [后端地址]
"""

from __future__ import annotations

import sys
import urllib.error
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DIST = Path(r"E:\软件开发实训\frontend\dist")
BACKEND = "http://127.0.0.1:8001"


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, directory: str | None = None, backend: str = BACKEND, **kwargs):
        self.backend = backend
        super().__init__(*args, directory=directory, **kwargs)

    def log_message(self, format: str, *args) -> None:  # noqa: A002 - 基类签名
        pass

    def _proxy(self) -> bool:
        if not self.path.startswith("/api/"):
            return False
        body = None
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            body = self.rfile.read(length)
        request = urllib.request.Request(
            self.backend + self.path,
            data=body,
            method=self.command,
            headers={key: value for key, value in self.headers.items() if key.lower() not in {"host", "content-length"}},
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                payload = response.read()
                self.send_response(response.status)
                for key, value in response.headers.items():
                    if key.lower() in {"transfer-encoding", "connection", "content-encoding"}:
                        continue
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return True
        except urllib.error.HTTPError as error:
            payload = error.read()
            self.send_response(error.code)
            self.send_header("Content-Type", error.headers.get("Content-Type", "application/json"))
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return True

    def do_GET(self) -> None:  # noqa: N802 - 基类签名
        if self._proxy():
            return
        target = self.translate_path(self.path)
        if not Path(target).exists() and "." not in Path(self.path).name:
            self.path = "/index.html"
        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        if not self._proxy():
            self.send_error(405)

    def do_PUT(self) -> None:  # noqa: N802
        if not self._proxy():
            self.send_error(405)

    def do_PATCH(self) -> None:  # noqa: N802
        if not self._proxy():
            self.send_error(405)

    def do_DELETE(self) -> None:  # noqa: N802
        if not self._proxy():
            self.send_error(405)


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 4180
    backend = sys.argv[2] if len(sys.argv) > 2 else BACKEND
    handler = partial(Handler, directory=str(DIST), backend=backend)
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    print(f"serving {DIST} on http://127.0.0.1:{port} -> {backend}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
