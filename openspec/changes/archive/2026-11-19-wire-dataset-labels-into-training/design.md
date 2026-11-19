## Context

见 `proposal.md`。训练侧的契约已经完整：

- `backend/app/api/v1/endpoints/training.py:27` 接受 `dataset_id`；
- `backend/app/services/training_batches.py:246-275` 用 CSV 标签替换 SZZ 标签，记录 `config["uploaded_matched"]`；
- `backend/app/services/training_batches.py:424-425` 把 `dataset_id` 落进批次配置。

缺两件事：

1. 后端**没有** `GET /datasets` 列表接口（只有导入、上传、样本查询、删除四个路由），训练页无从列出可选数据集——需要补一个只读列表接口。
2. 前端没有标签来源入口，也没有展示匹配条数。

## Goals / Non-Goals

**Goals**

- 训练页能把「标签来源」从仓库 SZZ 切换为某个上传数据集，并把匹配条数反馈给用户。
- 失败原因（无匹配样本、样本不足）直接可见。

**Non-Goals**

- 不改预测链路：上传 CSV 只有 `commit_hash + label`，没有特征，无法直接预测（这是数据本身的限制，不是缺陷）。
- 不做数据集与仓库的预匹配预览接口（需要新后端接口，超出本次范围；匹配数在训练批次返回后展示）。

## Decisions

### 决策 0：补一个 `GET /datasets` 只读列表接口

- 返回 `{ total, items: [{ id, dataset_key, name, source_url, label_scheme, sample_count, quality_note, uploaded_at }] }`，按 `imported_at` 倒序，不分页（数据集是人工上传的，量级在个位数到几十）。
- 备选：让前端从「样本查询」反推数据集——否决，那要先知道 id，循环论证。
- 这条需求写进 delta 的 `dataset-upload` 规格「数据集列表查询」，与 `训练样本标签来源选择` 一起归档。

### 决策 1：标签来源作为训练表单里的一个单选组，而不是新增页面

- 位置：训练页「训练配置」卡片顶部，两个选项「仓库 SZZ 标签（默认）」与「上传数据集」。
- 选「上传数据集」时展开一个 `Select`，数据来自 `GET /datasets`，展示 `name`、`sample_count`、`uploaded_at`。
- 备选：在数据集页提供「用这个数据集训练」按钮跳转。否决——训练参数（模型、特征集、超参）在训练页，跳转会把用户已填的参数丢掉。

### 决策 2：把 `dataset_id` 放进 `TrainRequest`，随训练请求一次性提交

- `TrainRequest.dataset_id?: number`；只有选择数据集模式时才带上，默认模式不传（后端按 `None` 走 SZZ 标签）。
- 训练批次返回后读取 `config.dataset_id` / `config.uploaded_matched`，在批次卡片展示「标签来源：<数据集名>，匹配 N 条」。
- 数据集名称在发起训练时缓存到组件状态，因为批次接口只回 `dataset_id`。

### 决策 3：空数据集的引导与禁用

- `GET /datasets` 返回空时，选项文案变为「暂无上传数据集」，并在下方给出「前往数据集页上传 CSV」的按钮（复用现有 `goTo({ view: "datasets" })`）。
- 选择「上传数据集」但未选中具体数据集时，提交按钮禁用，避免后端收到 `dataset_id: null` 却以为是数据集模式。

## Risks / Trade-offs

- [用户以为上传数据集能直接预测] → 选项下方常驻一句说明：「上传 CSV 只提供标签，特征仍取本仓库已算好的特征」。
- [匹配数为 0 时后端直接 422] → 前端把 `INSUFFICIENT_LABELED_SAMPLES` 的错误 message 原样展示，并提示换数据集或先跑仓库分析。
- [数据集被删除后批次仍引用旧 id] → 批次详情只展示 id 与匹配数，不回查数据集名称，不会 404。
