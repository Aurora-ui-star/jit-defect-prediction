"""下载 Chrome for Testing（官方 Chrome 构建，免安装）到 E 盘。"""

import io
import os
import zipfile
from pathlib import Path
from urllib.request import urlopen

os.environ.setdefault("https_proxy", "http://127.0.0.1:7897")

TARGET = Path(r"E:\browsers\chrome")
VERSIONS = "https://googlechromelabs.github.io/chrome-for-testing/last-known-good-versions.json"


def main() -> None:
    import json

    with urlopen(VERSIONS, timeout=60) as response:
        payload = json.loads(response.read().decode("utf-8"))
    version = payload["channels"]["Stable"]["version"]
    url = f"https://storage.googleapis.com/chrome-for-testing-public/{version}/win64/chrome-win64.zip"
    print("version:", version, "url:", url, flush=True)

    TARGET.mkdir(parents=True, exist_ok=True)
    with urlopen(url, timeout=1800) as response:
        data = response.read()
    print("downloaded:", len(data), "bytes", flush=True)

    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        archive.extractall(TARGET)

    exe = TARGET / "chrome-win64" / "chrome.exe"
    print("exists:", exe.exists(), "path:", exe, flush=True)


if __name__ == "__main__":
    main()
