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

### D4：取消是「停止 + 保留已入库数据」

- `POST /repositories/{id}/cancel` 把 `QUEUED` / `RUNNING` 的仓库置为 `CANCELED`，返回已入库提交数；
  已是终态时幂等返回当前状态。
- 管线在**每个阶段开始前** `refresh` 仓库状态，遇到 `CANCELED` 抛 `PipelineCancelled`；
  阶段内部无法中断（例如一次 git clone），但克隆结束后不会再继续后续阶段。
- worker 捕获 `PipelineCancelled` 时返回 `CANCELED`，不把任务标记为 FAILED；数据库里已写入的提交保留。

### D5：CSV 预测的输入契约

- `multipart/form-data`：`file`（CSV）+ `model_run_id`；
- CSV 必须包含 `commit_hash` 与 Kamei 14 维特征（短名 `NS`…`NUC` 或列名 `f1_ns`…`f14_nuc` 均可）；
- 只支持 `kamei14` 特征集的模型；语义特征无法从 CSV 提供，返回 `FEATURE_SET_MISMATCH`；
- 缺列/编码错误/无有效行返回新增错误码 `PREDICTION_UPLOAD_INVALID`；单行特征非法则跳过并计入 `skipped`；
- 预测不写 `prediction` 表，只返回逐行结果，避免把临时清单混进仓库风险数据。

### D6：作者列用可空迁移，不强制 CSV 提供

`dataset_sample.author` 可空，上传时按 `author` / `author_name` / `commit_author` / `developer` / `dev`
识别；没有该列的历史样本保持 `null`，前端已有「—」占位。

### D7：模型列表过滤放在接口层

`GET /models` 先按 AUC 取列表，再按 `repository_id` 与 `scope` 过滤（模型量级小，不需要改 SQL）。
`scope` 只接受 `repo` / `global` / `dataset`：`cross` 是「相对当前仓库」的视角，需要仓库上下文，
不适合作为列表过滤值。

## Risks

- `repository_ids` 只过滤样本，不做权限校验（仓库不存在时只是没有样本）；
  显式传空列表按「全部仓库」处理，避免把「没选」误解成「一个都不选」。
- `model_scope` 新增 `dataset` 取值属于向后兼容扩展，旧客户端会走默认分支。
