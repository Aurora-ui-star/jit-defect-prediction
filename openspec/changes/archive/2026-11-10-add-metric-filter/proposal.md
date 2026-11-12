## Why

《本周分工》C2 要求「评价指标可勾选」：接口支持 `metrics=auc,mcc`，前端勾选后表格只显示勾选列。当前 `GET /models`（API-06）固定返回全部 6 项评估指标，前端模型对比表只能整表展示，无法按需精简列。

## What Changes

- `GET /models` 新增可选查询参数 `metrics`（逗号分隔的指标键名），只返回勾选的指标字段；不传时返回全部，保持向后兼容。
- 固定字段（id / name / model_type / feature_set / trained_at / is_active）始终返回，不受过滤影响。
- 非法指标键名返回 `INVALID_METRIC`，与既有「非法 feature_set 报 INVALID_FEATURE_SET」的口径一致。
- 前端模型管理页新增指标列勾选，勾选后表格与「多模型对比」区只显示对应列。

## Capabilities

### New Capabilities
- 无

### Modified Capabilities
- `model-training`：新增「指标列过滤」需求

## Impact

- 接口清单不变（仍为既有 `GET /models`，仅增加查询参数）。
- 不新增数据表。
- 新增 1 个错误码 `INVALID_METRIC`。
- 前端 `ModelManagementPage` 增加指标列勾选控件，`api/models.ts` 的 `fetchModels` 支持传 `metrics`。
- 向后兼容：不传 `metrics` 的既有调用行为完全不变。
