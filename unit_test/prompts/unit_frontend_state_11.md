# 前端 URL 状态机

## 一、基本信息

| 项目 | 内容 |
|---|---|
| 生成时间 | 2026-11-19 |
| 使用工具 | DeepSeek Harness |
| 模型版本 | deepseek-v3.2 |
| 对应测试文件 | `frontend/src/unit/consoleState.unit.test.ts` |
| 被测模块 | `frontend/src/state/consoleState.ts` |
| 用例数 | 29 |
| 上下文输入 | 被测源码、项目 `AGENTS.md`、考核说明「单元测试」章节 |

## 二、提示词原文

```text
请为 frontend/src/state/consoleState.ts 生成 vitest 单元测试骨架（文件首行声明 jsdom 环境），覆盖默认状态、view/repo/commit 的推断、非法值兜底、level 的 MEDIUM 归一为 null、page/size 越界、排序/粒度/特征集/演示开关、序列化往返、mergeConsoleState、writeConsoleState、goTo、resetConsoleStoreForTests。核心断言写 TODO(人工)。
```

## 三、输出摘要

生成 29 条用例，覆盖解析、序列化、合并与导航副作用。

- 每个文件头包含「AI 辅助说明」块：用例总数、三类来源比例、工具与提示词路径。
- 核心业务断言行已逐条人工复核，断言注释统一为 `# Assert（已复核）`。

## 四、人工审核记录

| 审核项 | 结果 | 备注 |
|---|---|---|
| 用例场景是否覆盖正常/边界/异常 | 通过 | 解析、序列化往返、非法值兜底、分页重置与服务订阅均有用例 |
| 参数化数据是否符合业务口径 | 通过 | 查询串参数组逐条核对 |
| 核心断言是否逐条复核 | 通过 | 29 条逐条核对；1 条最简用例改为手写 |
| 是否存在连库/联网/真实模型调用 | 否 | jsdom 环境，仅操作 `location.search` 与 localStorage |
| 审核人 | 本人 |
