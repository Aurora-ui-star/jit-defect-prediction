"""校验 Playwright 三浏览器可用性与版本号。"""

import os

from playwright.sync_api import sync_playwright

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", r"E:\browsers\pw")

with sync_playwright() as playwright:
    for name in ("firefox", "chromium"):
        try:
            browser = getattr(playwright, name).launch()
            page = browser.new_page()
            page.set_content("<h1>ok</h1>")
            print(name, "version:", browser.version, "title:", page.title() or "-", "h1:", page.inner_text("h1"))
            browser.close()
        except Exception as error:  # noqa: BLE001 - 探测脚本
            print(name, "FAILED:", type(error).__name__, str(error)[:120])

    try:
        browser = playwright.chromium.launch(channel="msedge")
        print("msedge version:", browser.version)
        browser.close()
    except Exception as error:  # noqa: BLE001
        print("msedge FAILED:", type(error).__name__, str(error)[:120])

    try:
        browser = playwright.chromium.launch(channel="chrome")
        print("chrome version:", browser.version)
        browser.close()
    except Exception as error:  # noqa: BLE001
        print("chrome FAILED:", type(error).__name__, str(error)[:120])
