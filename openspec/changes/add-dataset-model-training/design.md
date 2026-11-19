# 设计：用公开数据集独立训练模型

## 背景

公开数据集（Kamei JIT 2013）自带 14 维 Kamei 特征与标签，但没有仓库真实提交哈希。原先「数据集只提供标签、特征取仓库」的实现方式对它完全无效：交集恒为 0。因此训练输入必须改成「数据集自带特征」，并彻底切断「数据集标签替换仓库标签」这条路径。

## 决策 1：训练时内存加载数据集，不把样本写进数据库

数据集原始文件不入库（AGENTS.md 约束），且 Kamei 有 227,417 行 —— 为了一次训练把 22 万行写进 `dataset_sample` 既慢又占库。改为：训练时调用 `get_loader(dataset_key).load()` 在内存中解析成带特征的样本，训练结束即释放。

代价是每次训练重新解析 CSV（约数秒），可接受。

## 决策 2：复用 `model_run` + `batch_id`，后台线程训练 + 既有批次查询

训练耗时与仓库训练同量级（经典模型、22 万行），不能阻塞 HTTP 请求。做法与 `training_batches` 一致：

- 先落 `ModelRun` 行（`status="PENDING"`、共享 `batch_id`、`repository_id=NULL`），立即返回 `batch_id`；
- 后台线程用独立 Session 训练、逐模型回写指标与状态；
- 前端轮询既有 `GET /training-batches/{batch_id}`，无需新查询接口。

## 决策 3：只支持 4 个经典模型

`ModelRegistry` 的深度学习模型依赖历史窗口（`history_windows`），而数据集没有窗口信息。因此数据集训练只允许 `logistic / random_forest / xgboost / naive_bayes`；请求里出现其它模型时按 `TRAIN_CONFIG_INVALID` 拒绝，并在提示中列出允许值。

## 决策 4：模型归属与生效

- `repository_id = NULL`（跨仓库通用模型），`config["scope"] = "dataset"`、`config["dataset_id"]`、`config["dataset_key"]`；
- **不自动改 `is_active`**：全局模型与数据集模型共享「`repository_id` 为空」这一作用域，自动生效会顶掉用户已选定的兜底模型。训练完成后由用户在模型管理页显式「设为生效」。
- 由于预测页会列出 `repository_id` 为空的所有模型，数据集模型训练完成后即可直接用于任意仓库的预测。

## 决策 5：特征列映射

`CsvLayout.feature_columns` 把 CSV 列名映射到本项目特征名（`FEATURE_TO_COLUMN` 的键）：

| Kamei 列 | 本项目特征 | 说明 |
| --- | --- | --- |
| ns | NS | 修改子系统数 |
| nm | ND | 修改目录数 |
| nf | NF | 修改文件数 |
| entropy | Entropy | 修改分布熵 |
| la | LA | 新增行数 |
| ld | LD | 删除行数 |
| lt | LT | 修改前文件行数 |
| fix | FIX | 是否为修复提交 |
| ndev | NDEV | 历史开发者数 |
| pd | AGE | 历史缺陷/老化度量 |
| sexp | SEXP | 开发者经验 |
| rexp | REXP | 近期经验 |
| exp | EXP | 子系统经验 |
| npt | NUC | 历史提交数 |

`committed_at` 由 `commitdate` 转换而来，用于时间切分。

## 决策 6：移除「上传数据集作训练标签」

该路径（`dataset_id` 取交集 + `uploaded_matched`）在规范层面删除，代码中同步移除：

- 后端：`training_batches` 的 `dataset_id` 分支、`training.py` 的请求字段、批次配置里的 `dataset_id` / `uploaded_matched`；
- 前端：训练页「样本标签来源」单选、数据集下拉、匹配条数展示、`TrainRequest.dataset_id`；
- 规范：`dataset-upload` 的「上传样本参与训练」整条需求移除。

上传数据集仍然保留「登记 + 查看样本」的能力，只是不再参与训练。

## 风险

- 数据集与仓库的特征分布不同，用它训练出的模型直接给仓库提交打分可能口径有偏差；这属于方法论问题，需在报告中标明「模型来源」。
- 22 万行训练耗时较长（经典模型约 1–3 分钟），前端需要能看到进度——靠既有批次轮询解决。
