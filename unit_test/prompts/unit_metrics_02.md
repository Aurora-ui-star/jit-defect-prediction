# 评估指标（AUC/F1/MCC/Recall@LOC/Popt）

## 一、基本信息

| 项目 | 内容 |
|---|---|
| 生成时间 | 2026-11-19 |
| 使用工具 | DeepSeek Harness |
| 模型版本 | deepseek-v3.2 |
| 对应测试文件 | `backend/tests/unit/test_unit_metrics.py` |
| 被测模块 | `app/offline/metrics.py` |
| 用例数 | 34 |
| 上下文输入 | 被测源码、项目 `AGENTS.md`、考核说明「单元测试」章节 |

## 二、提示词原文

```text
请为 backend/app/offline/metrics.py 生成单元测试骨架，覆盖 average_ranks、roc_auc、matthews_correlation、confusion_counts、effort_unaware_metrics、recall_at_effort、popt。重点覆盖：完美排序、反序、并列打分、单一类别、阈值为 0.5 时阈值本身判正例、长度为 0、全负例、工作量预算为 0、最优排序等于最差排序；长度不一致必须抛 ValueError。核心断言写 TODO(人工)。
```

## 三、输出摘要

生成 34 条用例，覆盖 6 个公开函数与 1 个内部函数；对退化输入（单一类别、全负例、零工作量）逐一给出期望值。

- 每个文件头包含「AI 辅助说明」块：用例总数、三类来源比例、工具与提示词路径。
- 核心业务断言行已逐条人工复核，断言注释统一为 `# Assert（已复核）`。

## 四、人工审核记录

| 审核项 | 结果 | 备注 |
|---|---|---|
| 用例场景是否覆盖正常/边界/异常 | 通过 | AUC 排序与退化、混淆四格、MCC 退化、Recall@预算、Popt 极值均有用例 |
| 参数化数据是否符合业务口径 | 通过 | 排名并列、标签退化、混淆计数参数组逐条核对 |
| 核心断言是否逐条复核 | 通过 | 34 条逐条核对；2 条最简用例改为手写 |
| 是否存在连库/联网/真实模型调用 | 否 | 纯数值计算 |
| 审核人 | 本人 |
