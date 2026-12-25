## 1. 数据层

- [x] 1.1 `model_run` 增加 `test_scores`（JSON，可空）+ 迁移 `0018_model_run_test_scores`
- [x] 1.2 训练写入测试集打分：`training_batches` 与 `global_model` 两条路径都写 `{"labels": [...], "scores": [...]}`

## 2. 指标计算

- [x] 2.1 `EffortUnawareMetrics` 增加 `recall`，由既有混淆矩阵得出
- [x] 2.2 新增 `services/model_metrics.py`：按仓库 `threshold_high`（全局模型取默认值）重算 F1 / Precision / Recall；无 `test_scores` 时回落存值且 `threshold=None`

## 3. 接口

- [x] 3.1 `GET /models` 的 `f1` / `precision` 改读时重算，新增 `recall` 与 `threshold` 字段
- [x] 3.2 历史记录（无 `test_scores`）返回存值且 `threshold` 为 `null`

## 4. 前端

- [x] 4.1 `api/models.ts` 类型补 `recall` / `threshold`，评估页增加「Recall（按阈值）」列

## 5. 文档与规格一致性

- [x] 5.1 `docs/本周分工.md` 的 C8 条目补完成说明

## 6. 验证

- [x] 6.1 验证 1.1：`alembic upgrade head` / `downgrade` 正反向可执行，历史记录该列为 `NULL`
- [x] 6.2 验证 1.2：单测断言训练后 `run.test_scores` 与测试集长度一致
- [x] 6.3 验证 2.1：单测断言全正例命中时 recall=1、无正例时为 0
- [x] 6.4 验证 2.2：单测覆盖仓库阈值、全局阈值、历史记录三类
- [x] 6.5 验证 3.1：接口测试断言同一记录在阈值 0.7 与 0.5 下返回不同的 F1 / Precision，AUC 不变
- [x] 6.6 验证 3.2：接口测试断言响应字段
- [x] 6.7 验证 4.1：前端用例断言列渲染与空值显示为破折号
- [x] 6.8 验证 5.1：条目下写明阈值来源与回落口径
- [ ] 6.9 手工验证：在仓库设置里把 `threshold_high` 从 0.7 调到 0.5，评估页的 F1 / Precision / Recall 随之变化，AUC 不变，输出走查记录
