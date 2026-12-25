"""集成测试一键执行：pytest → newman → 报告。

一条命令产出报告里需要的全部实测数字，任何人都能重跑得到同样口径的结果：

    python integration_test/tools/run_all.py

三步各留下机读产物，`gen_reports.py` 只从这些产物读数，不再写死：

1. pytest  → integration_test/junit.xml（用例数/通过数/失败数/耗时）
             integration_test/tools/endpoint_hits.json（真实命中的端点，用于算覆盖率）
2. newman  → integration_test/postman/newman_report.json（请求数/断言数/失败数）
3. 报告    → integration_test/report.docx / report_api.html / 个人交付文档

为什么不让 gen_reports 自己去猜数：报告一旦出现「跑出来的」和「写进去的」两个数，
评审只要重跑一次就会发现对不上，比没有数字更糟。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INTEGRATION = ROOT / "integration_test"
PYTHON = ROOT / "backend" / ".venv" / "Scripts" / "python.exe"


def _python() -> str:
    """优先用后端虚拟环境（pytest/requests 都装在那里）。"""
    return str(PYTHON) if PYTHON.is_file() else sys.executable


def _python_with_docx() -> str:
    """找一个能 import docx、openpyxl、pymysql 的解释器来生成报告。

    后端 venv 装了测试与报告依赖（含 MySQL 驱动），系统 Python 可能缺 pymysql。
    这里逐个探测而不是写死，避免换机器后又跑不通。
    """
    candidates = [str(PYTHON), sys.executable, "python", "python3"]
    for exe in candidates:
        try:
            probe = subprocess.run(
                [exe, "-c", "import docx, openpyxl, pymysql"],
                capture_output=True,
                timeout=60,
            )
            if probe.returncode == 0:
                return exe
        except (OSError, subprocess.TimeoutExpired):
            continue
    raise SystemExit(
        "找不到能导入 python-docx 的解释器。请先执行：\n"
        f"  {sys.executable} -m pip install python-docx openpyxl"
    )


def step(title: str) -> None:
    print(f"\n{'=' * 62}\n{title}\n{'=' * 62}")


def write_run_meta() -> None:
    """在开跑前记录被测提交，报告里的「被测版本」从这里读，绑定到数据真正跑出来的那一刻。

    只写当前 HEAD 的短 sha 与分支；拿不到 git 就写空，gen_reports 退回当前 HEAD。
    """
    meta = {"commit": "", "branch": "", "started_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT, capture_output=True, text=True, timeout=15,
        ).stdout.strip()
        branch = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=ROOT, capture_output=True, text=True, timeout=15,
        ).stdout.strip()
        meta["commit"] = commit
        meta["branch"] = branch if branch and branch != "HEAD" else "dev"
    except Exception:  # noqa: BLE001 - 无 git 环境照常跑，版本栏会写「未取到」
        pass
    (INTEGRATION / "tools" / "run_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def run_pytest() -> int:
    """跑 pytest，留下 junit.xml 与覆盖率探针产物。"""
    step("[1/3] pytest + requests（含端点覆盖率探针）")
    cmd = [
        _python(),
        "-m",
        "pytest",
        "integration_test/scripts",
        # 苏雪燕负责的业务断言/并发/链路 12 项不在本人的 193 项统计口径内，
        # 单独执行（test_it_business / concurrency / pipeline），避免报告数字混淆
        "--ignore=integration_test/scripts/test_it_business.py",
        "--ignore=integration_test/scripts/test_it_concurrency.py",
        "--ignore=integration_test/scripts/test_it_pipeline.py",
        "-q",
        "--no-header",
        f"--junitxml={INTEGRATION / 'junit.xml'}",
        f"--html={INTEGRATION / 'report_api.html'}",
        "--self-contained-html",
        "-p",
        "integration_test.tools.coverage_probe",
    ]
    return subprocess.run(cmd, cwd=ROOT).returncode


def run_newman() -> int:
    """跑 newman；运行器会自动采集真实 id 并在结束后清理残留数据。"""
    step("[2/3] newman（Postman Collection）")
    cmd = [_python(), "integration_test/tools/run_newman.py"]
    return subprocess.run(cmd, cwd=ROOT).returncode


def run_reports() -> int:
    """生成 Word 报告、提示词、个人交付文档。"""
    step("[3/3] 生成报告（数字全部取自上面两步的产物）")
    cmd = [_python_with_docx(), "integration_test/tools/gen_reports.py"]
    return subprocess.run(cmd, cwd=ROOT).returncode


def _load_backend_env() -> None:
    """读取 backend/.env，让 newman 复用后端数据库与测试账号配置。"""
    env_file = ROOT / "backend" / ".env"
    if not env_file.is_file():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def main() -> int:
    _load_backend_env()
    write_run_meta()
    pytest_code = run_pytest()
    newman_code = run_newman()
    # 即使有用例失败也继续生成报告：报告里会如实写出失败数，
    # 这比让报告停留在上一轮的「全通过」有用得多。
    report_code = run_reports()

    step("汇总")
    print(f"pytest 退出码: {pytest_code}")
    print(f"newman 退出码: {newman_code}")
    print(f"报告生成退出码: {report_code}")
    print(f"\n产物：\n  {INTEGRATION / 'report.docx'}")
    print(f"  {INTEGRATION / 'report_api.html'}")
    print(f"  {ROOT / 'docs' / 'testing' / '韦东川-集成测试.docx'}")
    if pytest_code or newman_code or report_code:
        print("\n有步骤未成功，请查看上方输出。")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
