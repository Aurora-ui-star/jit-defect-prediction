## Why

评审员需要一个入口把待审的公开仓库交给系统，并在解析期间看到进度。Sprint 0 只建立了工程脚手架与数据表，没有任何接入与解析能力，因此本变更交付「从仓库地址到提交元数据落库」这条链路，它是特征工程、模型训练的前置依赖。

## What Changes

- 引入 `repository-analysis` 能力规格：Git 仓库接入（含地址校验与去重）、提交历史解析、提交数上限保护、分析任务状态查询、分析任务幂等重试。
- 实现 API-01「创建仓库分析任务」与 API-02「查询仓库列表」。
- 建立统一响应信封与全局错误码表，作为后续所有接口的公共契约。
- 建立以「仓库 + 提交哈希」为幂等键的写入策略。

## Capabilities

### New Capabilities
- `repository-analysis`: Git 仓库接入、提交历史解析、提交数上限保护、任务状态查询与幂等重试

### Modified Capabilities
- 无

## Impact

- 归档后 `openspec/specs/repository-analysis/` 生效。
- 接口表新增 API-01、API-02；统一响应信封与错误码表成为全局约定。
- 依赖 Sprint 0 已建立的 `repository` / `commit` 表。
- 不在本期交付：SZZ 缺陷标注、公开缺陷数据集导入、缺陷类型标注（由 `add-szz-labeling` 引入）。
