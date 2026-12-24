## Context

- 清洗口径见 `app/services/cleaning.py`：`_has_missing` 判断任一特征为 `NULL`；
  `drop_missing` 把这类样本标记为 `is_excluded`。
- `feature_vector` 的 14 列原先 `nullable=False`，导致 `_has_missing` 永远为 False。
- 训练 `_sample_from_row` 已对 `None` 返回 None；预测两条路径（A6、离线管线）直接 `float(getattr(...))`。

## Decisions

### D1：放开 NOT NULL，而不是用 -1 之类的哨兵值

哨兵值会和真实特征混淆（例如熵本来就是 0），而且清洗口径已经写成 `NULL`。
SQLite 用 `batch_alter_table` 重建表，MySQL 直接 MODIFY；迁移可回滚。
正常分析管线始终写满 14 列，因此线上数据不受影响。

### D2：预测跳过缺特征样本，不填 0

- A6 `run_prediction`：构建输入行时发现任一所需专家特征为 None 就跳过该提交，
  响应 `skipped` 自然增加；
- 离线管线 `_predicting`：同样跳过，并在 `notes` 里报告跳过条数；
- 训练：沿用 `_sample_from_row` 的过滤，缺特征样本不参与训练。

### D3：脏仓库 seed 脚本可重复

脚本按 URL 查找演示仓库；存在则先清空其提交/特征再重建，保证每次运行得到同样的
`duplicates / missing / inconsistent` 计数，便于截图与验收。

## Risks

- 放开 nullable 后，若未来有代码直接对特征做算术而不判空，可能抛 TypeError；
  本项目所有读取点（训练样本组装、预测输入、分布统计）都已判空。
- 迁移在 SQLite 上会重建表，演示库数据量小可接受；生产库建议在低峰执行。
