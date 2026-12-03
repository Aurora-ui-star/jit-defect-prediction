## Context

- `app/services/model_scope.py` 已实现 `scope_of()`：`repository_id` 非空 → `repo`；
  `config.scope == "dataset"` 或历史 `dataset_id` / `data_source` → `dataset`；否则 `global`。
- 但 `prediction_run.run_prediction()` 与 `prediction.resolve_review_model()` 仍各自写死三分类，
  数据集模型（`repository_id = NULL`）会落到 `global`。
- `dataset_sample` 表在迁移 0022 增加了 `committed_at` / `features`，上传解析已写入，
  只是 `GET /datasets/{id}/samples` 没有序列化出来。
- `global_model.train_global_model()` 通过 `FeatureVectorRepo.list_all_labeled()` 取全库样本，
  `validate_config()` 已支持 `hyperparams`，但没有从请求传入。

## Decisions

### D1：作用域统一调用 `scope_of()`，不再各写一份

仓库内模型仍按「是否属于当前仓库」区分 `repo` / `cross`；`repository_id` 为空时交给
`scope_of()` 区分 `global` 与 `dataset`。这样预测、风险列表、趋势、分布、导出共享同一口径。

### D2：样本预览字段直接透传已有列

`committed_at` 用 UTC ISO 字符串，`features` 原样返回 JSON 对象；缺失时为 `null`。
不新增迁移、不改上传解析——数据在 0022 就已入库。

### D3：全局训练的参数语义

- `repository_ids` 为空或未传：保持现状，使用全部仓库样本；
- 传了：只取这些仓库的已标注样本，并把排序后的 id 列表写入模型 `config.repository_ids`；
- `hyperparams`：原样交给 `train_all()`，同时写入 `config.hyperparams`，便于复现。

## Risks

- `repository_ids` 只过滤样本，不做权限校验（仓库不存在时只是没有样本）；
  显式传空列表按「全部仓库」处理，避免把「没选」误解成「一个都不选」。
- `model_scope` 新增 `dataset` 取值属于向后兼容扩展，旧客户端会走默认分支。
