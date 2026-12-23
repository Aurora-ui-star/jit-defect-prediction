"""一键执行 Postman 集成测试：采集真实 id → 生成环境 → 跑 newman → 汇总并清理。

用法（仓库根目录，后端已启动在 127.0.0.1:8000）：
    python integration_test/tools/run_newman.py

为什么需要这个运行器：
    newman 在不同版本下对运行时 `pm.environment.set` 的注入行为不一致（实测会导致
    `Authorization: Bearer ` 为空），因此改为「运行前把 token 与真实 id 写进环境文件」，
    Collection 只读取变量，保证一次跑通且结果可复现。
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "integration_test" / "tools"))

import gen_postman  # noqa: E402 - 需要在 sys.path 调整后导入

BASE_URL = os.environ.get("IT_BASE_URL", "http://127.0.0.1:8000")
API = "/api/v1"
TIMEOUT = 120
DB_PATH = ROOT / "backend" / "var" / "jit_it.db"


def _database_url() -> str:
    """取后端当前连接的数据库：优先环境变量，其次 backend/.env。"""
    url = os.environ.get("JIT_DATABASE_URL")
    if url:
        return url
    env_file = ROOT / "backend" / ".env"
    if env_file.is_file():
        for raw in env_file.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if line.startswith("JIT_DATABASE_URL="):
                value = line.split("=", 1)[1].strip().strip('"').strip("'")
                if value:
                    return value
    return f"sqlite:///{DB_PATH.as_posix()}"


def _insert_temp_model(name: str) -> str:
    """插入临时模型行；数据层兼容 SQLite 与 MySQL。"""
    url = _database_url()
    if url.startswith("sqlite"):
        connection = sqlite3.connect(DB_PATH)
        try:
            cursor = connection.execute(
                "insert into model_run (name, model_type, is_active, status) "
                "values (?, ?, 0, 'DONE')",
                (name, "logistic"),
            )
            connection.commit()
            return str(cursor.lastrowid)
        finally:
            connection.close()
    from sqlalchemy import create_engine, text

    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            result = connection.execute(
                text(
                    "insert into model_run (name, model_type, is_active, status) "
                    "values (:name, :model_type, 0, 'DONE')"
                ),
                {"name": name, "model_type": "logistic"},
            )
            return str(result.lastrowid)
    finally:
        engine.dispose()


def newman_executable() -> str:
    """定位 newman 入口：Windows 上是 .cmd 垫片，subprocess 不能直接执行 `newman`。"""
    found = shutil.which("newman")
    if found:
        return found
    candidate = Path(os.environ.get("APPDATA", "")) / "npm" / "newman.cmd"
    if candidate.exists():
        return str(candidate)
    raise FileNotFoundError("未找到 newman，请先执行 npm install -g newman")


def api(method: str, path: str, token: str | None = None, **kwargs):
    headers = kwargs.pop("headers", {})
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = requests.request(
        method, f"{BASE_URL}{API}{path}", headers=headers, timeout=TIMEOUT, **kwargs
    )
    return response


def collect_context() -> dict:
    """注册账号、采集真实 id、构造临时资源，返回环境变量字典。"""
    stamp = f"{int(time.time())}{uuid.uuid4().hex[:4]}"
    # 运行器登录用的账号。租户隔离后，新注册账号名下没有任何仓库/模型，
    # 采不到 id，Collection 里的 {{repo_id}} 等占位符就全空。
    # 因此优先用 IT_USERNAME / IT_PASSWORD 指定一个已有样本数据的账号；
    # 注册用例仍然使用独立的 register_username，避免 409 USERNAME_TAKEN。
    existing_user = os.environ.get("IT_USERNAME")
    existing_password = os.environ.get("IT_PASSWORD")
    login_name = existing_user or f"it_newman_{stamp}"
    login_password = existing_password or f"ItNewman!{stamp}"
    values: dict[str, str] = {
        "base_url": BASE_URL,
        "username": login_name,
        "password": login_password,
        # 注册用例需要独立账号，避免与运行器登录账号冲突（409 USERNAME_TAKEN）
        "register_username": f"it_newman_reg_{stamp}",
        "register_password": f"ItNewmanReg!{stamp}",
        "new_repo_url": f"https://github.com/it-fixture/newman-{stamp}.git",
        "new_dataset_name": f"it_newman_ds_{stamp}",
    }

    if not existing_user:
        registered = api("POST", "/auth/register", json={"username": values["username"], "password": values["password"]})
        assert registered.status_code == 201, f"注册失败：{registered.status_code} {registered.text[:200]}"
    login = api("POST", "/auth/login", json={"username": login_name, "password": login_password})
    assert login.status_code == 200, (
        f"登录失败：{login.status_code}；若设置了 IT_USERNAME/IT_PASSWORD，请确认账号已存在"
    )
    token = login.json()["data"]["token"]
    values["token"] = token

    repos = api("GET", "/repositories", token, params={"page": 1, "size": 50}).json()["data"]["items"]
    if not repos:
        print(
            "该账号名下没有仓库。租户隔离后每个账号只看自己的数据，"
            "请用 IT_USERNAME/IT_PASSWORD 指定一个已有样本仓库的账号。"
        )
        raise SystemExit(2)
    candidates: list[tuple[int, int, dict, dict, dict]] = []
    for candidate in repos:
        if candidate["status"] != "DONE" or not candidate["commits"]:
            continue
        payload = api(
            "GET",
            f"/repositories/{candidate['id']}/predictions",
            token,
            params={"size": 1},
        ).json()
        items = (payload.get("data") or {}).get("items") or []
        if not items:
            continue
        stats = api(
            "GET",
            f"/repositories/{candidate['id']}/sample-stats",
            token,
            params={"feature_set": "kamei14"},
        ).json()
        labeled = int(((stats.get("data") or {}).get("labeled")) or 0)
        models_response = api(
            "GET",
            "/models",
            token,
            params={"repository_id": candidate["id"], "scope": "repo", "size": 1},
        )
        repo_models = 0
        if models_response.status_code == 200:
            repo_models = int(
                ((models_response.json().get("data") or {}).get("total")) or 0
            )
        candidates.append((int(repo_models > 0), labeled, candidate, payload, items[0]))
    if candidates:
        # 优先选择有仓库模型且样本可训练的仓库，避免选到尾部正例不足的仓库
        trained = [row for row in candidates if row[0] == 1]
        pool = trained or candidates
        _, labeled, done, predictions, item = max(pool, key=lambda row: row[1])
        values["repo_id"] = str(done["id"])
        values["repo_threshold"] = str(done.get("threshold", 0.5))
        values["commit_hash"] = item["commit_hash"]
        values["model_run_id"] = str(predictions["data"]["model_run_id"])
    else:
        print(
            "该账号名下没有「已完成且有预测结果」的仓库，无法采集 newman 所需参数。"
            "请用 IT_USERNAME/IT_PASSWORD 指定一个已有样本仓库的账号。"
        )
        raise SystemExit(2)

    models = api("GET", "/models", token).json()["data"]["items"]
    evaluated = next((m for m in models if m.get("evaluated_at")), models[0])
    values["model_id"] = str(evaluated["id"])
    batch = next((m for m in models if m.get("batch_id") and not m["batch_id"].startswith("cmp-")), None)
    values["batch_id"] = batch["batch_id"] if batch else ""
    comparison = next(
        (m for m in models if m.get("batch_id", "").startswith("cmp-") and m["batch_id"].endswith("-expert")),
        None,
    )
    values["comparison_id"] = comparison["batch_id"][4:-7] if comparison else ""

    datasets = api("GET", "/datasets", token).json()["data"]["items"]
    values["dataset_id"] = str(datasets[0]["id"])
    values["dataset_key"] = datasets[0]["dataset_key"]

    # 临时仓库两条：一条供删除用例，一条供取消用例
    for key in ("temp_repo_id", "temp_repo_id2"):
        created = api(
            "POST",
            "/repositories",
            token,
            json={"url": f"https://github.com/it-fixture/newman-{key}-{stamp}.git"},
        )
        assert created.status_code in (200, 201), f"创建临时仓库失败：{created.text[:200]}"
        values[key] = str(created.json()["data"]["id"])

    # 临时数据集：按真实契约用原始 text/csv 体上传
    csv_body = (
        "commit_hash,is_buggy,NS,ND,NF,Entropy,LA,LD,LT,FIX,NDEV,AGE,SEXP,REXP,EXP,NUC\n"
        f"{stamp:0>40},1,1,1,1,0.5,13,12,97,1,0,0,0,0,0,0\n"
    )
    uploaded = api(
        "POST",
        "/datasets/upload",
        token,
        params={"name": f"it_newman_tmp_{stamp}"},
        data=csv_body.encode(),
        headers={"Content-Type": "text/csv"},
    )
    assert uploaded.status_code == 201, f"上传临时数据集失败：{uploaded.text[:200]}"
    values["temp_dataset_id"] = str(uploaded.json()["data"]["dataset"]["id"])

    # 临时模型：直接插入一行，供删除用例使用（不绕过接口断言，只准备数据）
    values["temp_model_id"] = _insert_temp_model(f"it-newman-dummy-{stamp}")

    values["_model_snapshot"] = json.dumps([m["id"] for m in models])
    return values


def cleanup(values: dict) -> list[str]:
    """回收运行期产生的残留资源，返回清理说明。"""
    notes: list[str] = []
    token = values["token"]

    # 恢复被阈值用例改动的原始阈值
    try:
        api(
            "PUT",
            f"/repositories/{values['repo_id']}/threshold",
            token,
            json={"threshold": float(values.get("repo_threshold") or 0.5)},
        )
        notes.append(f"已恢复仓库 {values['repo_id']} 阈值")
    except Exception as exc:  # noqa: BLE001
        notes.append(f"恢复阈值失败：{exc}")

    repos = api("GET", "/repositories", token, params={"size": 100}).json()["data"]["items"]
    for repo in repos:
        if "it-fixture/newman" in repo["url"]:
            api("DELETE", f"/repositories/{repo['id']}", token)
            notes.append(f"清理残留仓库 {repo['id']}")

    datasets = api("GET", "/datasets", token).json()["data"]["items"]
    for dataset in datasets:
        if str(dataset["name"]).startswith("it_newman_"):
            api("DELETE", f"/datasets/{dataset['id']}", token)
            notes.append(f"清理残留数据集 {dataset['id']}")

    snapshot = set(json.loads(values.get("_model_snapshot") or "[]"))
    models = api("GET", "/models", token).json()["data"]["items"]
    for model in models:
        if model["id"] not in snapshot and str(model["name"]).startswith("global-"):
            api("DELETE", f"/models/{model['id']}", token)
            notes.append(f"清理运行期新建全局模型 {model['id']}")
    return notes


def main() -> int:
    print("[1/4] 采集真实 id 与临时资源…")
    values = collect_context()

    print("[2/4]  生成 Collection 与环境文件…")
    outcome = gen_postman.build()
    gen_postman.OUT_DIR.mkdir(parents=True, exist_ok=True)
    gen_postman.COLLECTION.write_text(json.dumps(outcome, ensure_ascii=False, indent=2), encoding="utf-8")

    # 运行期环境文件（含真实 JWT 与口令）写到 backend/var，不进版本库；
    # 仓库里 integration_test/postman/jit_local.postman_environment.json 保持模板形态，
    # 这样「分工说明 9.2 要求该路径存在」与「不提交口令」两件事同时成立。
    runtime_env = gen_postman.RUNTIME_ENVIRONMENT
    runtime_env.parent.mkdir(parents=True, exist_ok=True)
    runtime_env.write_text(
        json.dumps(gen_postman.build_environment(values), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    gen_postman.write_template()

    report_path = gen_postman.OUT_DIR / "newman_report.json"
    print("[3/4] 执行 newman…")
    completed = subprocess.run(
        [
            newman_executable(), "run", str(gen_postman.COLLECTION),
            "-e", str(runtime_env),
            "--reporters", "json",
            "--reporter-json-export", str(report_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    print("[4/4] 汇总结果…")
    if not report_path.exists():
        print(completed.stdout[-2000:])
        print(completed.stderr[-2000:])
        return 2

    report = json.loads(report_path.read_text(encoding="utf-8"))
    run = report["run"]
    executions = run["executions"]
    passed = sum(1 for e in executions if e.get("response") and not [a for a in (e.get("assertions") or []) if a.get("error")])
    failed = len(executions) - passed
    print(f"请求总数 {len(executions)}｜断言全通过 {passed}｜存在失败 {failed}")
    print(f"断言失败条数 {len(run['failures'])}")
    for failure in run["failures"][:10]:
        source = (failure.get("source") or {}).get("name", "?")
        print(f"  - {source}: {failure.get('error', {}).get('message', '')[:120]}")

    _write_summary(report_path, run, len(executions), failed)

    notes = cleanup(values)
    for note in notes:
        print("清理：", note)

    return 0 if failed == 0 else 1


def _write_summary(report_path: Path, run: dict, requests: int, failed: int) -> None:
    """另存一份统计摘要，供仓库留证。

    完整报告约 12MB（含全部请求与响应体），进版本库既撑大仓库、又把测试账号的
    token 一起存了进去，所以只留统计部分。摘要与完整报告同源同时生成，
    不会出现「摘要说全过、实际有失败」的两份不一致数据。
    """
    stats = run.get("stats", {})
    summary = {
        "generated_at": run.get("timings", {}).get("completed"),
        "collection": (run.get("collection") or {}).get("info", {}).get("name"),
        "requests": {"total": requests, "failed": failed},
        "assertions": {
            "total": stats.get("assertions", {}).get("total"),
            "failed": stats.get("assertions", {}).get("failed"),
        },
        "failures": [
            {
                "item": (f.get("source") or {}).get("name"),
                "error": (f.get("error") or {}).get("message"),
            }
            for f in run.get("failures", [])
        ],
        "note": (
            "完整报告 newman_report.json 约 12MB（含全部请求与响应体，且带运行期 token），"
            "已被 .gitignore 忽略；执行 python integration_test/tools/run_newman.py 可重新生成。"
            "本文件为同一次执行的统计摘要。"
        ),
    }
    out = report_path.with_name("newman_summary.json")
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"摘要：{out.name}")


if __name__ == "__main__":
    sys.exit(main())
