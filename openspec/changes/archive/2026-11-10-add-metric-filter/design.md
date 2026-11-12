## Context

《本周分工》C2 要求接口支持 `metrics=auc,mcc`。当前 `GET /models` 固定返回 6 项指标，前端模型对比表无法按需精简。

## Decisions

- **接口按指标名过滤返回字段**：C2 明确要求「接口支持 `metrics=auc,mcc`」，故 `GET /models` 支持 `metrics` 查询参数，只返回勾选的指标字段，未勾选的字段省略；这是接口能力的唯一事实来源，由后端单测覆盖。
- **前端勾选后本地过滤列**：模型管理页数据量是个位到几十的量级，全量拉取一次后，勾选指标仅切换表格与「多模型对比」区列的显隐，不重新请求，交互更平滑；`fetchModels` 暴露 `metrics` 参数供未来按需拉取部分列的场景复用。
- **不传 = 返回全部**：向后兼容，现有调用（模型管理页默认加载）不传参数时行为不变。
- **固定字段不受过滤**：id / name / model_type / feature_set / trained_at / is_active 是身份与展示字段，始终返回。
- **非法指标名报错而非忽略**：静默忽略会掩盖前端拼写错误，与既有「非法 feature_set 报 INVALID_FEATURE_SET」的口径一致。

## Risks

- 现有 `fetchModels` 不传 `metrics`，行为不变，无回归风险。
- 若前端勾选控件与后端合法键集合不同步，会触发 `INVALID_METRIC`——由前端复用同一份 `MetricKey` 类型规避。
