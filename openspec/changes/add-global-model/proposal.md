## Why

图 3⑤ 要求「没训练时回退全局模型」。当前测试集正例不足的仓库（如 flask）在训练阶段
直接跳过，风险列表就没有结果，也不会标注用了哪个模型。

## What Changes

- 定义「全局模型」：`model_run.repository_id = NULL`，用所有仓库的已标注样本训练。
- 新增 `POST /models/global` 训练/刷新全局模型，训练完成后最优全局模型自动生效。
- 本仓库没有可用模型时，风险列表与离线预测回退到全局模型。
- 风险列表响应增加 `model_scope`（`repo` / `global`），前端可标注「使用全局模型」。

## Capabilities

### New Capabilities

- `global-model`：跨仓库全局模型的训练、生效与兜底

### Modified Capabilities

- 无

## Impact

- 接口：新增 1 个写接口；风险列表响应增加 1 个字段。
- 数据：无新表；全局模型与其他模型共用 `model_run`。
- 前端：风险列表可显示「模型来源：全局 / 本仓库」。
- 风险：全局模型会切换系统生效模型，前端模型管理页会看到 active 变化。
