## 1. 归因降级（#101）

- [x] 1.1 `_compute_attribution` 识别 LSTM/CNN/Transformer 并抛 `AttributionUnsupported`
- [x] 1.2 详情响应新增 `attribution_available` / `attribution_note`
- [x] 1.3 跳过时只记 info 日志，不刷异常栈
- [x] 1.4 回归测试：序列模型返回明确不支持

## 2. 训练任务结清（#102）

- [x] 2.1 `_run_batch` 成功/失败都调用 `finish_job`
- [x] 2.2 回归测试：线程批次结束后 `active_job_counts` 归零

## 3. 验证

- [x] 3.1 后端受影响测试通过
- [x] 3.2 后端全量 pytest / ruff
- [x] 3.3 CI 四项全绿（PR #104 已合入 dev，四项 CI success）

