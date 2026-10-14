## Why

后端产出风险概率后，评审员需要一个界面把「该先看哪几次提交」呈现出来。本变更交付 MVP 的前端页面与支撑它们的读取接口，是核心流程「选择仓库 → 查看风险提交列表」的落点。

## What Changes

- 引入 `web-console` 能力规格：风险提交列表（按概率降序、分页、未就绪提示）、风险提交筛选与排序、提交详情与特征明细。
- 实现 API-03「查询风险提交列表」与 API-04「查询提交详情与风险解释」。
- 实现仓库管理页、风险列表页、提交详情页，并补充前端单元测试。

## Capabilities

### New Capabilities
- `web-console`: 风险提交列表、风险提交筛选与排序、提交详情与特征明细

### Modified Capabilities
- 无

## Impact

- 归档后 `openspec/specs/web-console/` 生效。
- 接口表新增 API-03、API-04。
- 依赖 `add-baseline-prediction` 产出的预测结果与 `add-repo-ingestion` 的仓库进度接口。
- 不在本期交付：缺陷引入趋势看板、按模块的风险分布、风险清单导出、接口性能与易用性验收（由 `add-defect-dashboard`、`harden-delivery-and-performance` 引入）。
