## Context

阈值改为二分类 0.5（可仓库覆盖）后，`PUT /repositories/{id}/threshold` 只做了两件事：写阈值、按新阈值重分级 `Prediction.risk_level`。而 `model_run.f1 / precision / mcc` 是训练时按 0.5 算完就固定的，`recall` 甚至没有列。于是评估页展示的指标与风险列表的结论会随阈值越走越远——用户改完阈值看到「有缺陷 2 条」，评估页仍写着「F1 0.61（按 0.5 算）」。

评估页另有两处缺口：指标列固定 6 个，勾选能力只存在于模型管理页；模型列表 `filter(item => item.repository_id === repo)` 把全局模型滤掉，靠全局模型兜底的仓库在评估页看到空表。

## Goals

1. 阈值变化后，依赖阈值的指标同步变化，并记录所用阈值。
2. 指标与列表同口径，且重算口径可解释（不是拿全量预测冒充测试集）。
3. 评估页支持指标勾选与全局模型参与对比。

## Non-Goals

- 不重新训练、不重新推理：重算只改指标列。
- 不改 AUC / Recall@20%LOC / Popt 的口径（与阈值无关）。
- 不做多阈值曲线（阈值-F1 曲线）可视化，属后续增强。

## Decisions

### 决策 1：重算用训练时的测试集快照，而不是全仓库预测

若用「该仓库全部已标注预测」重算，F1/Precision 会包含训练集样本，数值被系统性抬高，且与训练时的 AUC（测试集口径）不同源，答辩时无法自圆其说。

因此训练结束时把测试集的 `labels` 与 `scores` 截断到 6 位小数后写入 `model_run.config["evaluation_sample"]`，重算时优先使用这份快照——同一批样本、只换阈值，指标变化完全由阈值解释。

旧模型没有该键（本 change 之前训练的模型）时回退到「按已落库预测 + 提交标签重算」，并在 `config["metrics_source"] = "predictions"` 标注口径；新模型写 `"test_split"`。两条路径都在页面文案里说明。

每模型 8 个模型 × 数千样本的 JSON 体积在几十 KB 量级，`model_run.config` 是 JSON 列，可接受；接口返回训练批次详情时由 `public_config()` 剔除该键，避免把大数组塞进 UI。

### 决策 2：`recall` 进 `effort_unaware_metrics` 的返回值，并新增列

`backend/app/offline/metrics.py` 内部早就算了 `recall = tp / (tp + fn)`，只是没放进 `EffortUnawareMetrics`。补字段后，训练与重算共用同一口径，不需要各写一遍。

新增 `model_run.recall` 与 `model_run.threshold` 两列：前者让四个 threshold-dependent 指标成套；后者让「这个 F1 是 0.5 还是 0.8 算的」可查。

### 决策 3：重算范围 = 该仓库产出过预测的模型

`ModelRun.repository_id == 仓库` 或「该仓库有该模型的预测记录」都算。全局模型（`repository_id IS NULL`）若在多个仓库产出过预测，则每个仓库改阈值时只重算「该仓库的测试集快照」——但快照是全局模型自己的测试集，与当前仓库无关。为避免混口径，全局模型的重算只在其 `evaluation_sample` 存在时按快照重算一次，与哪个仓库触发无关（结果幂等）。

### 决策 4：阈值写入放在重算之前

先 `regrade_repository_predictions` 再重算：即使重算失败，列表结论与阈值已一致；重算失败只影响评估页，错误向上抛，不让接口假装成功。

## Risks

- `config["evaluation_sample"]` 增加训练落库体积；已用 6 位小数与只在 `_execute` 成功路径写入来控制。
- 旧模型回退口径与训练口径不同，页面必须显式标注 `metrics_source`，否则会被当成同一口径比较。
- 迁移只加两个可空列，SQLite / MySQL 均可；旧行 `threshold` 为 NULL，页面显示「—」。
