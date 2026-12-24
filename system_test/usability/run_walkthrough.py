"""易用性主流程走查脚本：以首次使用身份完成「仓库管理→数据集→训练→评估→预测→风险提交」。

前置：
- 后端 127.0.0.1:8000 与前端 127.0.0.1:5173 已启动
- 演示账号 demo / demo123456 存在，仓库 #4（pallets/click）已预置分析、训练与预测数据
  （流程只覆盖界面操作，不含克隆/分析/训练/预测等待时间）
- Playwright 与 Chrome 已就绪（PLAYWRIGHT_BROWSERS_PATH=E:\\browsers\\pw）

用法：python system_test/usability/run_walkthrough.py [基地址]
输出：
- system_test/usability/walkthrough_result.json
- system_test/usability/screenshots/*.png
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", r"E:\browsers\pw")

from playwright.sync_api import Page, sync_playwright  # noqa: E402

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5173"
HERE = Path(__file__).resolve().parent
SHOTS = HERE / "screenshots"
RESULT = HERE / "walkthrough_result.json"

STEPS = [
    ("repositories", "仓库管理", "已接入仓库", True),
    ("datasets", "数据集", "样本总数", True),
    ("training", "模型训练", "训练配置", False),
    ("evaluation", "模型评估与管理", "模型指标", True),
    ("predict", "预测", "发起预测", False),
    ("risks", "风险提交", "风险提交列表", True),
]


def login(page: Page) -> None:
    page.goto(BASE + "/", wait_until="networkidle")
    if page.locator('input[name="username"]').count() == 0:
        return
    page.fill('input[name="username"]', "demo")
    page.fill('input[name="password"]', "demo123456")
    page.click('button[type="submit"]')
    page.wait_for_selector(".app-sidebar", timeout=30000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(800)


def ensure_light(page: Page) -> None:
    """若账号上次停留在深色模式，先切回浅色，保证主流程截图主题一致。"""
    toggle = page.locator('button[aria-label="切换到浅色模式"]')
    if toggle.count():
        toggle.first.click()
        page.wait_for_timeout(300)


def pick_repository(page: Page, keyword: str) -> None:
    """在顶栏全局仓库选择器中切换到指定仓库。"""
    if page.locator(".topbar-repo-select").count() == 0:
        raise RuntimeError("找不到顶栏仓库选择器")
    page.locator(".topbar-repo-select .ant-select-selector").click()
    page.wait_for_selector(".ant-select-dropdown", timeout=10000)
    option = (
        page.locator(".ant-select-dropdown .ant-select-item-option")
        .filter(has_text=keyword)
        .first
    )
    option.click()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(500)


def click_sidebar(page: Page, label: str) -> None:
    item = page.locator(".sidebar-nav-item").filter(has_text=label).first
    item.click(force=True)


def wait_view(page: Page, view: str, timeout: int = 10000) -> None:
    try:
        page.wait_for_function(
            "(value) => new URLSearchParams(location.search).get('view') === value",
            arg=view,
            timeout=timeout,
        )
    except Exception:
        # 默认视图可能不把 view 写进地址栏，交给后续文本条件判断
        pass


def wait_page_ready(
    page: Page, expected_text: str, require_rows: bool = False, timeout: int = 30000
) -> None:
    # 等 React 完成本次视图切换并触发数据请求，避免读到上一页的残留节点
    page.wait_for_timeout(250)
    predicate = """([text, requireRows]) => {
        const body = document.body ? document.body.innerText : "";
        const loading = body.includes("正在加载") || body.includes("正在读取样本");
        const rows = document.querySelectorAll("table tbody tr.ant-table-row").length;
        const ok = body.includes(text) && !loading && (!requireRows || rows > 0);
        return { ok, rows, loading };
    }"""
    deadline = time.monotonic() + timeout / 1000
    last: dict[str, object] = {"ok": False, "rows": 0, "loading": True}
    while time.monotonic() < deadline:
        last = page.evaluate(predicate, [expected_text, require_rows])
        if last.get("ok"):
            # 视图切换时可能出现「先出旧行、再进加载态」的短暂抖动，确认状态稳定
            page.wait_for_timeout(700)
            last = page.evaluate(predicate, [expected_text, require_rows])
            if last.get("ok"):
                break
        else:
            page.wait_for_timeout(200)
    if not last.get("ok"):
        raise RuntimeError(
            f"页面未就绪：text={expected_text} state={last}"
        )
    # 等异步数据请求稳定，但限制在 1 秒内，避免把轮询误当作加载完成
    try:
        page.wait_for_load_state("networkidle", timeout=1000)
    except Exception:
        pass


def main() -> int:
    SHOTS.mkdir(parents=True, exist_ok=True)
    started_at = datetime.now().isoformat(timespec="seconds")
    console_errors: list[str] = []
    steps: list[dict[str, object]] = []
    completed = False
    dark_theme_checked = False
    error = ""

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=r"E:\browsers\chrome\chrome-win64\chrome.exe",
            headless=True,
        )
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            locale="zh-CN",
        )
        page = context.new_page()
        page.on(
            "console",
            lambda message: console_errors.append(message.text)
            if message.type == "error"
            else None,
        )
        try:
            login(page)
            ensure_light(page)
            pick_repository(page, "pallets/click")
            page.screenshot(path=str(SHOTS / "00-login-repositories.png"))

            flow_start = time.monotonic()
            for index, (view, label, ready_text, require_rows) in enumerate(
                STEPS, start=1
            ):
                step_start = time.monotonic()
                step = {
                    "index": index,
                    "view": view,
                    "label": label,
                    "started_seconds": round(step_start - flow_start, 3),
                    "completed": False,
                    "error": "",
                }
                try:
                    click_sidebar(page, label)
                    if index > 1:
                        wait_view(page, view)
                    wait_page_ready(page, ready_text, require_rows=require_rows)
                    page.screenshot(path=str(SHOTS / f"{index:02d}-{view}.png"))
                    step["completed"] = True
                except Exception as exc:  # noqa: BLE001
                    step["error"] = str(exc)
                    page.screenshot(path=str(SHOTS / f"{index:02d}-{view}-error.png"))
                step["finished_seconds"] = round(time.monotonic() - flow_start, 3)
                step["duration_seconds"] = round(
                    time.monotonic() - step_start, 3
                )
                steps.append(step)
                if not step["completed"]:
                    break

            risk_step = next(
                (item for item in steps if item["view"] == "risks"), None
            )
            completed = bool(risk_step and risk_step["completed"])
            total_seconds = round(time.monotonic() - flow_start, 3) if steps else 0.0

            # 记录风险列表页是否真的出现数据行
            if completed:
                try:
                    row_count = page.locator("table tbody tr.ant-table-row").count()
                    page.screenshot(path=str(SHOTS / "07-risk-list.png"))
                except Exception as exc:  # noqa: BLE001
                    row_count = -1
                    error = str(exc)
            else:
                row_count = 0

            # 在风险列表页顺带验证一次深色主题（不计入 6 步主流程耗时）
            if completed:
                toggle = page.locator('button[aria-label="切换到深色模式"]')
                if toggle.count():
                    toggle.first.click()
                    page.wait_for_timeout(500)
                    page.screenshot(path=str(SHOTS / "08-dark-risks.png"))
                    dark_theme_checked = True
                    back = page.locator('button[aria-label="切换到浅色模式"]')
                    if back.count():
                        back.first.click()
                        page.wait_for_timeout(200)
        except Exception as exc:  # noqa: BLE001
            error = str(exc)
            total_seconds = 0.0
            row_count = 0
        finally:
            context.close()
            browser.close()

    finished_at = datetime.now().isoformat(timespec="seconds")
    result = {
        "method": "single-expert walkthrough (fresh browser context, prepared demo data)",
        "tester": "T1（专家走查）",
        "data_note": (
            "演示仓库 #4 pallets/click 已预置分析、训练与预测数据；"
            "6 步耗时只统计界面切换与数据就绪，不含克隆/分析/训练/预测等待"
        ),
        "dark_theme_checked": dark_theme_checked,
        "browser": "Chrome (Playwright headless)",
        "base_url": BASE,
        "started_at": started_at,
        "finished_at": finished_at,
        "steps": steps,
        "completed": completed,
        "completion_rate": 1.0 if completed else 0.0,
        "total_seconds": total_seconds,
        "steps_used": len(steps),
        "risk_table_rows": row_count,
        "console_errors": console_errors,
        "error": error,
    }
    RESULT.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if completed else 1


if __name__ == "__main__":
    raise SystemExit(main())
