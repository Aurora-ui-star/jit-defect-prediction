# === AI 辅助说明 ===
# 本文件共 14 条测试用例
# [AI生成]：3 条
# [AI生成-人工修改]：6 条
# [手写]：5 条
# 使用工具：DeepSeek
# 提示词见：system_test/prompts/security_01.docx
"""(苏雪燕) 安全测试执行脚本：越权 / 未授权 / 注入 / 上传。

在临时数据库上启动真实后端，逐项发起请求并把证据写到
system_test/security/evidence/，结果汇总到 results.json。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from test_support.server import (  # noqa: E402
    SECRET,
    current_user_id,
    db_factory,
    register_and_login,
    running_server,
)

EVIDENCE = Path(__file__).resolve().parent / "evidence"
RESULTS = Path(__file__).resolve().parent / "results.json"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _expired_token(user_id: int = 1) -> str:
    payload = _b64(json.dumps({"uid": user_id, "exp": int(time.time()) - 3600}).encode())
    signature = _b64(hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{signature}"


def _seed_repository(db_path: Path, url: str, owner_id: int) -> int:
    from app.models.repository import Repository

    Session = db_factory(db_path)
    with Session() as session:
        repository = Repository(url=url, status="DONE", owner_id=owner_id)
        session.add(repository)
        session.commit()
        return repository.id


#: 逐条用例的来源标注（AI-R1）：与文件头的汇总数一致。
CASE_SOURCES = {
    "SEC-001-detail": "[AI生成-人工修改]",
    "SEC-001-predictions": "[手写]",
    "SEC-001-export": "[AI生成]",
    "SEC-001-delete": "[手写]",
    "SEC-002-no-token": "[手写]",
    "SEC-002-expired": "[AI生成]",
    "SEC-002-forged": "[AI生成-人工修改]",
    "SEC-003-url": "[AI生成]",
    "SEC-003-dataset-name": "[AI生成-人工修改]",
    "SEC-003-query": "[手写]",
    "SEC-004-extension": "[AI生成-人工修改]",
    "SEC-004-content": "[AI生成-人工修改]",
    "SEC-004-size": "[手写]",
    "SEC-004-columns": "[AI生成-人工修改]",
}


def _record(case_id: str, name: str, attack: str, status: int, body: str, intercepted: bool) -> dict:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    text = (
        f"用例：{case_id} {name}\n"
        f"攻击输入：{attack}\n"
        f"响应状态：{status}\n"
        f"响应体：{body[:800]}\n"
        f"用例来源：{CASE_SOURCES.get(case_id, '[手写]')}\n"
        f"是否拦截：{'是' if intercepted else '否'}\n"
    )
    (EVIDENCE / f"{case_id}.txt").write_text(text, encoding="utf-8")
    return {
        "id": case_id,
        "name": name,
        "attack": attack,
        "status": status,
        "intercepted": intercepted,
        "source": CASE_SOURCES.get(case_id, "[手写]"),
        "evidence": f"evidence/{case_id}.txt",
    }


def run(base_url: str, db_path: Path) -> list[dict]:
    user_a, auth_a = register_and_login(base_url)
    user_b, auth_b = register_and_login(base_url)
    owner_a = current_user_id(base_url, auth_a)

    repo_a = _seed_repository(db_path, "https://github.com/security/user-a-repo", owner_a)
    repo_delete = _seed_repository(
        db_path, "https://github.com/security/delete-target", owner_a
    )
    results: list[dict] = []

    # [AI生成-人工修改] SEC-001-detail / -predictions / -export / -delete
    # SEC-001 水平越权：B 访问 A 的仓库详情 / 预测列表 / 导出 / 删除
    urls = {
        "detail": f"{base_url}/api/v1/repositories/{repo_a}",
        "predictions": f"{base_url}/api/v1/repositories/{repo_a}/predictions",
        "export": f"{base_url}/api/v1/repositories/{repo_a}/predictions/export",
        "delete": f"{base_url}/api/v1/repositories/{repo_delete}",
    }
    for suffix, url in urls.items():
        method = requests.delete if suffix == "delete" else requests.get
        response = method(url, headers=auth_b, timeout=10)
        results.append(
            _record(
                f"SEC-001-{suffix}",
                f"越权访问 A 的仓库（{suffix}）",
                f"用户 {user_b} 使用 A 的仓库 id={repo_a}",
                response.status_code,
                response.text,
                response.status_code in (403, 404),
            )
        )

    # [AI生成] SEC-002-no-token / -expired / -forged
    # SEC-002 未授权：无 token / 过期 token / 伪造 token
    protected = f"{base_url}/api/v1/repositories/{repo_a}"
    for label, headers in (
        ("no-token", {}),
        ("expired", {"Authorization": f"Bearer {_expired_token()}"}),
        ("forged", {"Authorization": "Bearer forged.payload.signature"}),
    ):
        response = requests.get(protected, headers=headers, timeout=10)
        results.append(
            _record(
                f"SEC-002-{label}",
                f"未授权访问（{label}）",
                label,
                response.status_code,
                response.text,
                response.status_code == 401,
            )
        )

    # SEC-003 注入：仓库地址 / 数据集名称 / 查询参数
    injection = "https://github.com/'; DROP TABLE repository;--"
    response = requests.post(
        f"{base_url}/api/v1/repositories",
        json={"url": injection},
        headers=auth_a,
        timeout=10,
    )
    results.append(
        # [AI生成-人工修改]
        _record(
            "SEC-003-url",
            "仓库地址 SQL 注入",
            injection,
            response.status_code,
            response.text,
            response.status_code == 400,
        )
    )

    csv_content = "commit_hash,is_defect_introducing\n" + "a" * 40 + ",true\n"
    response = requests.post(
        f"{base_url}/api/v1/datasets/upload",
        params={"name": "' OR '1'='1"},
        headers={**auth_a, "Content-Type": "text/csv"},
        data=csv_content.encode(),
        timeout=10,
    )
    results.append(
        # [AI生成-人工修改]
        _record(
            "SEC-003-dataset-name",
            "数据集名称注入",
            "' OR '1'='1",
            response.status_code,
            response.text,
            response.status_code >= 400,
        )
    )

    response = requests.get(
        f"{base_url}/api/v1/repositories/{repo_a}/feature-distribution",
        params={"feature": "f5_la' OR 1=1--", "stage": "before"},
        headers=auth_a,
        timeout=10,
    )
    results.append(
        # [AI生成-人工修改]
        _record(
            "SEC-003-query",
            "查询参数注入",
            "feature=f5_la' OR 1=1--",
            response.status_code,
            response.text,
            response.status_code == 400,
        )
    )

    # SEC-004 上传：扩展名、内容不符、超大文件、缺列
    response = requests.post(
        f"{base_url}/api/v1/datasets/upload",
        params={"name": "evil.exe"},
        headers={**auth_a, "Content-Type": "application/octet-stream"},
        data=csv_content.encode(),
        timeout=10,
    )
    results.append(
        # [AI生成-人工修改]
        _record(
            "SEC-004-extension",
            "错误扩展名上传（.exe 内容其实是合法 CSV）",
            "文件名 evil.exe，Content-Type application/octet-stream",
            response.status_code,
            response.text,
            response.status_code >= 400,
        )
    )

    response = requests.post(
        f"{base_url}/api/v1/datasets/upload",
        params={"name": "binary.csv"},
        headers={**auth_a, "Content-Type": "text/csv"},
        data=b"\x00\x01\x02\xff\xfe" * 100,
        timeout=10,
    )
    results.append(
        # [AI生成-人工修改]
        _record(
            "SEC-004-content",
            "内容与扩展名不符（二进制冒充 CSV）",
            "binary body",
            response.status_code,
            response.text,
            response.status_code == 400,
        )
    )

    oversized = b"a" * (100 * 1024 * 1024 + 1)
    response = requests.post(
        f"{base_url}/api/v1/datasets/upload",
        params={"name": "oversize.csv"},
        headers={**auth_a, "Content-Type": "text/csv"},
        data=oversized,
        timeout=180,
    )
    results.append(
        # [AI生成-人工修改]
        _record(
            "SEC-004-size",
            "超大文件上传（>100 MB）",
            "101 MB CSV",
            response.status_code,
            response.text,
            response.status_code == 400,
        )
    )

    response = requests.post(
        f"{base_url}/api/v1/datasets/upload",
        params={"name": "missing-column.csv"},
        headers={**auth_a, "Content-Type": "text/csv"},
        data=b"commit_hash\n" + b"a" * 40 + b"\n",
        timeout=10,
    )
    results.append(
        # [AI生成-人工修改]
        _record(
            "SEC-004-columns",
            "缺少必要列的上传",
            "只有 commit_hash 列",
            response.status_code,
            response.text,
            response.status_code == 400,
        )
    )

    return results


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="security-", ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)
        with running_server(tmp_path / "security.db", tmp_path / "models") as base_url:
            results = run(base_url, tmp_path / "security.db")
    RESULTS.write_text(
        json.dumps(
            {"generated_at": datetime.now().isoformat(timespec="seconds"), "cases": results},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    intercepted = sum(1 for item in results if item["intercepted"])
    print(f"安全用例 {len(results)} 条，拦截 {intercepted} 条，未拦截 {len(results) - intercepted} 条")
    for item in results:
        flag = "拦截" if item["intercepted"] else "未拦截"
        print(f"{item['id']:24} {flag:4} HTTP {item['status']}")


if __name__ == "__main__":
    main()
