# === AI 辅助说明 ===
# 本文件共 1 条测试用例
# [AI生成]：0 条
# [AI生成-人工修改]：1 条
# [手写]：0 条
# 使用工具：DeepSeek
# 提示词见：integration_test/prompts/integration_pipeline_01.docx
"""(苏雪燕) 集成测试：跨模块链路。

验证一条提交从「模型加载 → 特征预处理 → 推理 → 结果落库 → 接口返回」
五个环节的数据一致性，并打印每一环的中间值。
"""

from __future__ import annotations

import requests

from test_support.server import db_factory


# [AI生成-人工修改]
def test_it_p01_prediction_pipeline_chain(backend, auth, seeded) -> None:
    """五环链路：模型产物、特征维度、推理数量、落库结果、详情返回一致。"""
    base_url = backend["base_url"]
    repository_id = seeded["repository_id"]
    model_id = seeded["model_id"]

    # ① 模型加载：模型记录存在，产物文件在服务端模型目录里
    models = requests.get(
        f"{base_url}/api/v1/models",
        params={"repository_id": repository_id},
        headers=auth,
        timeout=10,
    ).json()["data"]["items"]
    assert models
    model = next(item for item in models if item["id"] == model_id)
    artifact = backend["models_dir"] / f"{model_id}.pkl"
    assert artifact.is_file(), f"模型产物缺失：{artifact}"
    print(f"[1/5] 模型加载：id={model_id} feature_set={model['feature_set']}")

    # ② 特征预处理：取前 5 条样本，确认 14 维特征齐全且为数值
    samples = requests.get(
        f"{base_url}/api/v1/repositories/{repository_id}/samples",
        params={"page": 1, "size": 5},
        headers=auth,
        timeout=10,
    ).json()["data"]["items"]
    assert samples
    first = samples[0]
    feature_keys = [key for key in first["features"] if key.startswith("f")]
    assert len(feature_keys) == 14, feature_keys
    assert all(isinstance(value, (int, float)) for value in first["features"].values())
    print(f"[2/5] 特征预处理：commit={first['commit_hash'][:10]} 维度={len(feature_keys)}")

    # ③ 推理：用同一个模型对仓库重新预测
    run = requests.post(
        f"{base_url}/api/v1/predictions/run",
        json={"model_run_id": model_id, "repository_id": repository_id},
        headers=auth,
        timeout=60,
    )
    assert run.status_code == 200, run.text
    run_data = run.json()["data"]
    assert run_data["predicted"] == seeded["predicted"]
    assert 0 < run_data["created"] + run_data["updated"] <= run_data["predicted"]
    print(
        f"[3/5] 推理：model={model_id} predicted={run_data['predicted']} "
        f"created={run_data['created']} updated={run_data['updated']}"
    )

    # ④ 结果落库：风险列表能查到该仓库的预测
    predictions = requests.get(
        f"{base_url}/api/v1/repositories/{repository_id}/predictions",
        params={"page": 1, "size": 10},
        headers=auth,
        timeout=10,
    ).json()["data"]
    assert predictions["total"] == seeded["predicted"]
    top = predictions["items"][0]
    assert 0.0 <= top["risk_probability"] <= 1.0
    print(
        f"[4/5] 结果落库：total={predictions['total']} "
        f"top={top['commit_hash'][:10]} p={top['risk_probability']:.4f}"
    )

    # ⑤ 接口返回：提交详情的概率与列表一致，阈值可追溯
    detail = requests.get(
        f"{base_url}/api/v1/commits/{top['commit_hash']}",
        headers=auth,
        timeout=10,
    ).json()["data"]
    repository = requests.get(
        f"{base_url}/api/v1/repositories/{repository_id}",
        headers=auth,
        timeout=10,
    ).json()["data"]
    assert abs(detail["risk_probability"] - top["risk_probability"]) < 1e-9
    assert repository["threshold"] is not None
    print(
        f"[5/5] 接口返回：commit={top['commit_hash'][:10]} "
        f"p={detail['risk_probability']:.4f} threshold={repository['threshold']}"
    )

    # 链路一致性：列表与详情引用同一个模型
    assert detail["model_run_id"] == model_id


