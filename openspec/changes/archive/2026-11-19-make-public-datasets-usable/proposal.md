## Why

当前「公开数据集」导入只登记来源、标签口径与一条质量结论，样本本身没有落库：导入成功后既不能在数据集页查看，也不能用于训练，用户只能看到一个数字。课程要求明确要求系统「能加载保存现有公开的软件缺陷数据集」，并针对标签粒度、语言覆盖和数据质量给出应对；只登记元信息不满足「加载保存」，也让这个入口显得没有实际价值。

## What Changes

- 公开数据集导入时把解析后的样本写入 `dataset_sample`，与 CSV 上传共用同一张表。
- `dataset` 表记录导入质量明细：原始行数、无效行、重复行、正例数，页面不再解析质量结论文本。
- `dataset_sample` 增加可选 `defect_type`、来源项目、提交时间与 14 维特征，用于展示缺陷类型/项目分布，并为后续直接在该数据集上训练保留数据。
- CSV 加载器支持公开数据集常见列名（`commit` / `commit_id` / `sha` / `transactionid`、`buggy` / `label` / `bug`、`bug_type` / `type`），并识别 Kamei 的 `ns…sexp` 14 维特征列。
- 新增 `scripts/prepare_kamei_dataset.py`：把老师提供的 `jit.zip`（6 个项目）合并成本系统可导入的 CSV。
- 数据集页新增「数据集资产」视图：列表、质量明细、标签与缺陷类型分布、样本预览、删除。
- 公开数据集可以作为与「仓库 + SZZ」并列的训练数据源：用数据集自带的 14 维特征按时间切分，训练 8 种模型并记录两类指标。
- 数据集页明确展示两条数据来源路径（自己收集 / 公开数据集）；基准训练入口收口到模型训练页，并支持把最优模型提升为全局默认。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `dataset-upload`: 公开数据集导入落库样本、质量明细与缺陷类型；新增样本分布统计。
- `model-training`: 新增公开数据集基准训练，模型不绑定仓库，默认不参与生效模型竞争。
- `web-console`: 数据集页新增数据来源引导、已导入数据集资产视图与基准训练面板。

## Impact

- 后端：新增 Alembic 迁移 `0024_dataset_quality_details`；`Dataset` 与 `DatasetSample` 增加字段；导入接口返回质量明细。
- 前端：`DatasetImportCard` 展示质量明细；新增 `DatasetRegistryCard`；数据集页接入列表与样本预览。
- 测试：补充样本落库、缺陷类型、分布统计与前端数据集资产视图用例。
