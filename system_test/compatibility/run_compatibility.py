"""三浏览器兼容性执行：Chrome / Edge / Firefox 打开同一批页面并截图。

前置：
- `python system_test/compatibility/serve_dist.py 4180 http://127.0.0.1:8001` 已启动
- 隔离库里有 demo / demo123456

用法：python system_test/compatibility/run_compatibility.py [基地址]
输出：system_test/compatibility/screenshots/<browser>/*.png + summary.json
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", r"E:\browsers\pw")

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:4180"
HERE = Path(__file__).resolve().parent
SHOTS = HERE / "screenshots"

PAGES = [
    ("repositories", "/?view=repositories"),
    ("datasets", "/?view=datasets&repo=2"),
    ("training", "/?view=training&repo=2"),
    ("risk", "/?view=risk&repo=2"),
    ("dashboard", "/?view=dashboard&repo=2"),
]


def login(page) -> None:
    page.goto(BASE + "/", wait_until="networkidle")
    page.fill('input[name="username"]', "demo")
    page.fill('input[name="password"]', "demo123456")
    page.click('button[type="submit"]')
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(1500)


def capture(browser, label: str) -> dict:
    directory = SHOTS / label
    directory.mkdir(parents=True, exist_ok=True)
    context = browser.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN")
    page = context.new_page()
    errors: list[str] = []
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    page.on("pageerror", lambda error: errors.append(str(error)))

    result = {"browser": label, "version": browser.version, "errors": errors, "pages": []}
    try:
        login(page)
        page.screenshot(path=str(directory / "00-login.png"))
        for name, path in PAGES:
            page.goto(BASE + path, wait_until="networkidle")
            page.wait_for_timeout(2500)
            target = directory / f"{name}.png"
            page.screenshot(path=str(target), full_page=False)
            result["pages"].append({"name": name, "url": page.url, "title": page.title(), "screenshot": str(target)})
    finally:
        context.close()
    return result


def main() -> None:
    results = []
    with sync_playwright() as playwright:
        targets = []

        chrome = Path(r"E:\browsers\chrome\chrome-win64\chrome.exe")
        if chrome.exists():
            targets.append(("chrome", lambda: playwright.chromium.launch(executable_path=str(chrome))))
        targets.append(("edge", lambda: playwright.chromium.launch(channel="msedge")))
        targets.append(("firefox", lambda: playwright.firefox.launch()))

        for label, launcher in targets:
            browser = launcher()
            try:
                results.append(capture(browser, label))
                print(f"[ok] {label} {browser.version}", flush=True)
            except Exception as error:  # noqa: BLE001 - 兼容性脚本需要记录而非中断
                print(f"[fail] {label}: {type(error).__name__} {error}", flush=True)
                results.append({"browser": label, "error": f"{type(error).__name__}: {error}"})
            finally:
                browser.close()

    (HERE / "summary.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps([{"browser": item["browser"], "version": item.get("version"), "errors": len(item.get("errors") or [])} for item in results], ensure_ascii=False))


if __name__ == "__main__":
    main()
