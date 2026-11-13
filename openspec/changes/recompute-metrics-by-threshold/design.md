## Context

A3 已把风险阈值落到 `repository.threshold_high / threshold_medium`（未配置时回落到全局 `settings.risk_threshold_high`），并能在保存时重分级存量预测。但评估指标是训练时用 `effort_unaware_metrics(labels, scores)` 的默认 0.5 阈值一次性算好写库的，改阈值对它们没有影响。

要让指标随阈值变化，必须能重新计算——而重新计算的前提是**测试集的标签与打分**。它们目前在训练结束时就被丢弃了。

## Goals / Non-Goals

**Goals**

- 阈值变化后，评估页的 F1 / Precision / Recall 立刻反映新阈值，不需要重训。
- Recall 作为按阈值计算的指标对外暴露（现有接口只有 Recall@20%LOC，二者含义不同）。
- 历史模型记录不被破坏：没有测试集打分的旧记录仍能展示原有指标。

**Non-Goals**

- 不重算 AUC（与阈值无关）与 Popt / Recall@20%LOC（effort-aware，取决于工作量排序而非阈值）。
- 不把 `model_run.f1` 等列改写成新阈值下的值——那会破坏「训练那一刻」的审计口径。
- 不在阈值保存时批量重算并持久化指标：读时计算即可，避免两份真相。

## Decisions

### D1：测试集打分存 `model_run.test_scores`（JSON），不新建表

存 `{"labels": [...], "scores": [...]}` 两个等长数组即可：

- 每批训练产出的 8 个模型共用同一测试集，但每个模型打分不同，所以按模型记录各存一份；
- 测试集约占全量 20%，千级样本时单条约几十 KB，远低于 MySQL JSON 上限；
- 新建 `evaluation_sample` 表要写「模型 × 样本」两倍行数，查询与迁移都更重，收益仅是规范化。

备选方案「只存混淆矩阵」被否决：混淆矩阵只对应一个阈值，无法在阈值变化后重算。

### D2：预测为正类的阈值取 `threshold_high`

风险分级里 `threshold_high` 是「高风险」的下界，也就是「模型认为会出缺陷」的判定线；`threshold_medium` 只是分级中间线，不适合作为二分类判定。因此：

- 仓库模型：`thresholds_for(repository)[0]`；
- 全局模型（`repository_id IS NULL`）：`settings.risk_threshold_high`。

### D3：旧记录回落存值，并用 `threshold = null` 明示

`test_scores` 为空时（本变更之前训练的模型）：

- `f1` / `precision` 返回 `model_run` 里存的值（0.5 口径），`recall` 返回 `null`（历史列里没有存 recall）；
- `threshold` 返回 `null`，前端据此标注「按训练时 0.5 阈值」。

这样既不会让历史卡片变空，也不会把旧值伪装成「按当前阈值算出」。

### D4：`recall` 加在 `EffortUnawareMetrics` 里

混淆矩阵（`confusion_counts`）已经产出 tp/tn/fp/fn，补 `recall = tp / (tp + fn)` 只是多一个字段；所有构造点都在 `effort_unaware_metrics` 内部，改造成本为零。

## Risks / Trade-offs

- **存储增长**：每批 8 条记录各带一份测试集打分。缓解：只存 test 子集；失败模型不写。
- **读取变慢**：`GET /models` 每条记录多一次 JSON 解析与一次仓库查询。缓解：模型记录数量级在百条以内；仓库阈值先按 id 缓存到字典，避免重复查询。
- **口径混淆**：训练接口返回与评估页可能不同（前者 0.5、后者按阈值）。缓解：接口返回 `threshold` 字段，前端在列头与提示里写明「按阈值 X 重算」。

## Migration Plan

1. `alembic upgrade head` 新增可空列，历史记录保持 `NULL`；
2. 重新训练一次后，新记录才有 `test_scores`；
3. 回滚：`downgrade` 删除该列，指标回落到 `model_run` 存值。
