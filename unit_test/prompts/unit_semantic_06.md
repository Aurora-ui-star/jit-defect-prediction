# 语义特征提取与编码器

## 一、基本信息

| 项目 | 内容 |
|---|---|
| 生成时间 | 2026-11-19 |
| 使用工具 | DeepSeek Harness |
| 模型版本 | deepseek-v3.2 |
| 对应测试文件 | `backend/tests/unit/test_unit_semantic.py` |
| 被测模块 | `app/offline/semantic.py` |
| 用例数 | 16 |
| 上下文输入 | 被测源码、项目 `AGENTS.md`、考核说明「单元测试」章节 |

## 二、提示词原文

```text
请为 backend/app/offline/semantic.py 生成单元测试骨架，覆盖 feature_set_for、SemanticBatch.total、extract_semantic_vector(s)、TransformersCodeEncoder.encode 与缺依赖降级。要求：不加载真实 CodeBERT 权重、不联网，用假 torch/tokenizer 替身；覆盖分批调用次数、超过 max_tokens 的截断标记、文本数量与向量数量不一致抛错；核心断言写 TODO(人工)。
```

## 三、输出摘要

生成 16 条用例，用假张量与假分词器覆盖 encode 全流程；未安装依赖时断言抛出可读 RuntimeError。

- 每个文件头包含「AI 辅助说明」块：用例总数、三类来源比例、工具与提示词路径。
- 核心业务断言行已逐条人工复核，断言注释统一为 `# Assert（已复核）`。

## 四、人工审核记录

| 审核项 | 结果 | 备注 |
|---|---|---|
| 用例场景是否覆盖正常/边界/异常 | 通过 | 特征集判定、批次计数、单条/批量提取、数量不符、空输入与缺依赖均有用例 |
| 参数化数据是否符合业务口径 | 通过 | 特征集参数组逐条核对 |
| 核心断言是否逐条复核 | 通过 | 16 条逐条核对；2 条最简用例改为手写 |
| 是否存在连库/联网/真实模型调用 | 否 | 使用 FakeEncoder 与 FakeRepo，不加载 CodeBERT |
| 审核人 | 本人 |
