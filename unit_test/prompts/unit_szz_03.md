# SZZ 缺陷引入标注

## 一、基本信息

| 项目 | 内容 |
|---|---|
| 生成时间 | 2026-11-19 |
| 使用工具 | DeepSeek Harness |
| 模型版本 | deepseek-v3.2 |
| 对应测试文件 | `backend/tests/unit/test_unit_szz.py` |
| 被测模块 | `app/offline/szz.py` |
| 用例数 | 41 |
| 上下文输入 | 被测源码、项目 `AGENTS.md`、考核说明「单元测试」章节 |

## 二、提示词原文

```text
请为 backend/app/offline/szz.py 生成单元测试骨架，覆盖 classify_defect_type 的 8 类关键词、fix_commits、suspect_commits、_merge_ranges、_mentions、defect_introducing_map、label_defect_introducing、label_defect_types。要求：中英文关键词都要测；覆盖词内误匹配（如 "prefix" 不含 "fix" 语义）；覆盖区间相邻/重叠/被包含三种合并情形；覆盖修复提交自身被排除；用假仓库与 progress 回调，不读真实 git。核心断言写 TODO(人工)。
```

## 三、输出摘要

生成 41 条用例，含 8 类缺陷类型命中与落空、CJK 包含匹配、ASCII 词边界、区间合并的不变量。

- 每个文件头包含「AI 辅助说明」块：用例总数、三类来源比例、工具与提示词路径。
- 核心业务断言行已逐条人工复核，断言注释统一为 `# Assert（已复核）`。

## 四、人工审核记录

| 审核项 | 结果 | 备注 |
|---|---|---|
| 用例场景是否覆盖正常/边界/异常 | 通过 | 8 类关键词、空历史、根提交、零行数、相邻与重叠区间均有用例 |
| 参数化数据是否符合业务口径 | 通过 | 关键词与期望结果逐条核对 |
| 核心断言是否逐条复核 | 通过 | 41 条逐条核对；2 条最简用例改为手写 |
| 是否存在连库/联网/真实模型调用 | 否 | 仅使用 FakeRepo 与内存构造的 CommitInfo |
| 审核人 | 本人 |
