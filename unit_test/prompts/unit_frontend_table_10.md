# 前端指标格式化与模型命名

## 一、基本信息

| 项目 | 内容 |
|---|---|
| 生成时间 | 2026-11-19 |
| 使用工具 | DeepSeek Harness |
| 模型版本 | deepseek-v3.2 |
| 对应测试文件 | `frontend/src/unit/modelTable.unit.test.ts` |
| 被测模块 | `frontend/src/utils/modelTable.ts` |
| 用例数 | 17 |
| 上下文输入 | 被测源码、项目 `AGENTS.md`、考核说明「单元测试」章节 |

## 二、提示词原文

```text
请为 frontend/src/utils/modelTable.ts 生成 vitest 单元测试骨架，覆盖 featureSetLabel、metricText、MODEL_METRIC_COLUMNS、modelDisplayName。要求：指标三位小数与空值破折号；模型命名覆盖仓库/全局/数据集三种前缀（含 dataset-<key>-<type>-<batch> 的裁剪）；核心断言写 TODO(人工)。
```

## 三、输出摘要

生成 17 条用例，覆盖格式化、列顺序与六种模型命名。

- 每个文件头包含「AI 辅助说明」块：用例总数、三类来源比例、工具与提示词路径。
- 核心业务断言行已逐条人工复核，断言注释统一为 `# Assert（已复核）`。

## 四、人工审核记录

| 审核项 | 结果 | 备注 |
|---|---|---|
| 用例场景是否覆盖正常/边界/异常 | 通过 | 特征集标签、指标格式化、列顺序、未知算法回退均有用例 |
| 参数化数据是否符合业务口径 | 通过 | 小数位与模型命名参数组逐条核对 |
| 核心断言是否逐条复核 | 通过 | 17 条逐条核对；1 条最简用例改为手写 |
| 是否存在连库/联网/真实模型调用 | 否 | 纯函数，无 DOM |
| 审核人 | 本人 |
