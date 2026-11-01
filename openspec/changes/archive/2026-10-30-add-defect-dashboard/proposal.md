## Why

风险列表只能回答「这次提交危不危险」，回答不了「这个项目整体在变好还是变差」「哪个模块是重灾区」。本变更补齐面向管理视角的统计视图，并把风险清单导出为可交付的文件。

## What Changes

- 向 `web-console` 能力域**新增**三项需求：缺陷引入趋势看板（周 / 月）、按模块的风险分布、风险清单导出（CSV）。
- 实现 API-05「缺陷引入趋势（周 / 月）」。
- 导出内容的行集 MUST 与当前筛选条件一致。

## Capabilities

### New Capabilities
- 无

### Modified Capabilities
- `web-console`: 新增缺陷引入趋势看板、按模块的风险分布、风险清单导出三项需求

## Impact

- 接口表新增 API-05。
- 趋势聚合与按模块聚合对 `commit` / `prediction` 的查询压力上升，性能由 `harden-delivery-and-performance` 验证。
- 依赖 `add-risk-console` 已建立的风险列表筛选语义（导出复用同一套筛选条件）。
