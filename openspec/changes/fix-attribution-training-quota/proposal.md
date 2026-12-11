## Why

Sprint 3 集成测试（韦东川）发现两个后端缺陷：

- **#101**：LSTM / CNN / Transformer 预测后查看提交详情，SHAP 归因每次抛
  `AttributeError: 'NoneType' object has no attribute 'dim'`，`top_factors` 恒为空；
- **#102**：线程训练模式 `_run_batch` 结束后从不调用 `finish_job`，
  `training_job` 永久停在 PENDING，账号训练 2 次后配额被占满，再也无法训练。

## What Changes

- 序列模型归因：在 SHAP/LIME 入口明确识别 LSTM/CNN/Transformer，跳过归因并返回
  `attribution_available=false` + `attribution_note`，不再刷异常栈；
- 训练任务：`_run_batch` 无论成功/失败都调用 `training_jobs.finish_job`，
  释放任务配额与租约；
- 补回归测试：序列模型归因说明、线程训练结束后 PENDING 清零。

## Capabilities

### New Capabilities

- `attribution-capability-reporting`：模型不支持归因时返回明确状态而非空数据
- `training-job-lifecycle`：线程模式训练任务结束时正确结清

### Modified Capabilities

- 无

## Impact

- API：提交详情响应新增 `attribution_available` 与 `attribution_note` 字段；
- 训练：`training_job` 不再累积 PENDING，配额可正常释放；
- 前端无需改动（已有降级展示，可利用新字段优化提示）。
