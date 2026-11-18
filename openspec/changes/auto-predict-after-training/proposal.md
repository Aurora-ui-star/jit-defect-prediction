## Why

训练和预测现在是两步：用户训练完还要去「预测」页选模型、选仓库再点一次，风险列表才有数据。
这不符合「即时缺陷预测」的直觉，也容易让人误以为系统坏了（训练完风险列表仍是空的）。

## What Changes

- 训练批次完成后，自动用本批 AUC 最高的模型给该仓库做一次预测；
- 预测结果写入 `prediction` 表，风险列表立即可查；
- 批次 `config` 记录 `auto_prediction`（使用的模型 id、预测条数），便于追溯；
- 自动预测失败不拖垮训练：只记 warning 与错误信息，训练批次仍按 DONE/FAILED 返回；
- 可通过请求配置 `auto_predict=false` 关闭（默认开启）。

## Capabilities

### New Capabilities

- `auto-prediction`：训练完成后自动预测当前仓库

### Modified Capabilities

- 无

## Impact

- 接口：`POST /repositories/{id}/train` 行为变化——训练完成后会多出预测记录；响应字段不变，批次 config 多一个 `auto_prediction`；
- 数据：训练完成后 `prediction` 表新增该仓库的预测行（幂等 upsert）；
- 性能：训练结束多一次批量推理（2000 条提交约秒级），后台线程内执行，不阻塞请求返回。
