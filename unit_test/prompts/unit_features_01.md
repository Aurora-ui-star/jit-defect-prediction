# Kamei 14 维特征计算

## 一、基本信息

| 项目 | 内容 |
|---|---|
| 生成时间 | 2026-11-19 |
| 使用工具 | DeepSeek Harness |
| 模型版本 | deepseek-v3.2 |
| 对应测试文件 | `backend/tests/unit/test_unit_features.py` |
| 被测模块 | `app/offline/features.py` |
| 用例数 | 36 |
| 上下文输入 | 被测源码、项目 `AGENTS.md`、考核说明「单元测试」章节 |

## 二、提示词原文

```text
请为 backend/app/offline/features.py 生成 pytest 单元测试骨架。要求：(1) 覆盖 dirname_of、subsystem_of、entropy、is_bugfix、size_and_diffusion、history_features、commit_features 系列；(2) 每个函数给出正常/边界/异常三类用例，用 parametrize 表驱动；(3) 不允许连接 git 仓库或文件系统，用假仓库对象注入；(4) 边界值包括空变更集、零行数、90 天窗口边界、窗口外提交、词内关键词；(5) 核心业务断言只写 TODO(人工)，不要替我下结论。
```

## 三、输出摘要

生成 36 条用例，含 FEATURE_TO_COLUMN 与 ALL_FEATURES 的一致性校验；假仓库注入避免真实 git 调用。

- 每个文件头包含「AI 辅助说明」块：用例总数、三类来源比例、工具与提示词路径。
- 核心业务断言行已逐条人工复核，断言注释统一为 `# Assert（已复核）`。

## 四、人工审核记录

| 审核项 | 结果 | 备注 |
|---|---|---|
| 用例场景是否覆盖正常/边界/异常 | 通过 | 目录/子系统、熵、bugfix 关键词、规模与历史特征、名称表一致性均有用例 |
| 参数化数据是否符合业务口径 | 通过 | 目录、关键词、熵值三组参数表逐条核对 |
| 核心断言是否逐条复核 | 通过 | 36 条逐条核对；2 条最简用例改为手写 |
| 是否存在连库/联网/真实模型调用 | 否 | 使用内存构造的 CommitInfo 与 FakeRepo |
| 审核人 | 本人 |
