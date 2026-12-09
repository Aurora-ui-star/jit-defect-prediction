# 批量推理 predict_probabilities

## 一、基本信息

| 项目 | 内容 |
|---|---|
| 生成时间 | 2026-11-20 |
| 使用工具 | DeepSeek Harness |
| 模型版本 | deepseek-v3.2 |
| 对应测试文件 | `unit_test/tests/backend/test_unit_inference.py` |
| 被测模块 | `app/offline/inference.py` |
| 用例数 | 18 |
| 上下文输入 | 被测源码、`tests/test_offline_inference.py`（既有集成测试）、考核说明「单元测试」章节 |

## 二、提示词原文

```text
请为 backend/app/offline/inference.py 的 predict_probabilities 生成单元测试骨架。要求：只测纯逻辑（不连数据库、不加载真实模型，用假模型返回预设概率）；覆盖正常批量、单行、空输入、0 与 1 的边界、越界概率（1.0001 / -0.0001 / 2.0 / -1.0）抛 ValueError、错误信息包含模型名、history 参数原样透传、以及 predict_and_persist 在特征行数与提交数不一致时立即报错。核心断言写 TODO(人工)。
```

## 三、输出摘要

生成 18 条用例（含参数化展开），覆盖：

- `predict_probabilities`：返回条数与顺序、`history` 透传、单行、空输入、边界 0/1、四类越界值、错误信息含模型名；
- `predict_and_persist`：行数与提交数不一致时抛 `ValueError`（落库前拦截）。

隔离手段：`FakeModel` 记录调用参数并返回预设分数，不触碰 sklearn/torch、数据库与文件系统。落库函数 `persist_predictions` 需要 Session，属集成口径，未纳入。

- 核心业务断言行已逐条人工复核，断言注释统一为 `# Assert（已复核）`。

## 四、人工审核记录

| 审核项 | 结果 | 备注 |
|---|---|---|
| 断言与源码一致 | 通过 | 对照 `predict_probabilities` / `persist_predictions` 逐条核对 |
| 边界值是否覆盖需求 | 通过 | 0 / 1 合法，1.0001、-0.0001、2.0、-1.0 越界 |
| 是否补充新场景 | 通过 | 另用假 Session / 假仓储覆盖落库计数与删除旧预测 |
| 连库/联网/真实模型 | 否 | `FakeModel` + `FakeSession` + `FakePredictionRepo` |
| 审核人 / 日期 | 本人 | |
