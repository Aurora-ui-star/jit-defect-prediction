## Context

见 `proposal.md`。现状：

- 判定函数 `backend/app/models/prediction.py:36` 的 `classify_risk(probability, high=0.7, medium=0.3)` 返回三档；`RISK_LEVEL` 列宽 10，存 `HIGH/MEDIUM/LOW` 文本。
- 仓库级阈值是 `repository.threshold_high` / `threshold_medium` 两列（迁移 `0016_repository_thresholds`），读取入口 `backend/app/services/thresholds.py:14`，写入入口 `PUT /repositories/{id}/threshold`（`backend/app/api/v1/endpoints/repositories.py:203-220`）。
- 全局默认值来自 `backend/app/core/config.py:29-30`，env 前缀 `JIT_`。
- 同一套三档语义在前端出现 5 处（`frontend/src/utils/risk.ts`、`utils/riskList.ts`、`state/consoleState.ts`、`pages/RiskListPage.tsx`、`pages/EvaluationPage.tsx`）。
- 单元测试直接断言 0.7/0.3 边界（`backend/tests/test_schema_constraints.py:190-199`、`backend/tests/test_api_thresholds.py`）。
- 数据库可能是 SQLite（测试）或 MySQL 8（部署），迁移必须两种方言都能跑。

## Goals / Non-Goals

**Goals**

- 提交级判定只剩「有缺陷 / 无缺陷」，边界由可由仓库覆盖的单一阈值决定，默认 0.5。
- 存量数据在迁移中完成重分级，升级后不出现 MEDIUM 级预测。
- 前端所有入口的文案、筛选、统计与后端口径一致。

**Non-Goals**

- 不做概率校准（A5）。未校准模型在 0.5 上可能判出很少的正例，这是已知取舍，通过「仓库可改阈值」缓解，不阻塞本次改造。
- 不改代码行级可疑度（`backend/app/services/localization.py` 的 `MEDIUM_THRESHOLD=0.33`），它衡量单行相对严重度，不是提交级概率。
- 不改模块占比配色（`frontend/src/utils/moduleRisk.ts` 的 0.5/0.2 分档），它表达的是模块间相对占比。

## Decisions

### 决策 1：沿用 `HIGH` / `LOW` 作为存储与 API 令牌，只把语义解释为「有缺陷 / 无缺陷」

- 备选 A：把枚举改成 `DEFECT` / `CLEAN`。语义更贴切，但要改数据库存量值、API 契约、前端类型、20 余个测试夹具，收益仅是命名。
- 备选 B（采纳）：保留 `HIGH` / `LOW`，把 `MEDIUM` 从**提交级**判定中移除，仍保留在 `RiskLevel` 枚举里供行级可疑度使用。
- 理由：改动面最小，且历史 CSV 导出、前端演示数据、第三方脚本不会因为令牌改名而失效。

### 决策 2：仓库级阈值合并为单列 `defect_threshold`

- 新列可空，`NULL` 表示沿用全局 `JIT_DEFECT_THRESHOLD`（默认 0.5）。
- 迁移 `0018_defect_threshold`：加列 → `UPDATE repository SET defect_threshold = threshold_high`（保留用户已配置的判定线）→ 用 `batch_alter_table` 删除 `threshold_high` / `threshold_medium`（SQLite 不支持 `DROP COLUMN` 之前的版本，batch 模式会重建表）。
- API 响应 `threshold` 总是返回生效值（仓库值或全局默认），与旧行为一致。
- 备选：保留两列、让 `medium` 恒等于 `high`。否决——会留下一个语义为空的列，并且 `0 < medium < high` 的既有校验无法表达二分类。

### 决策 3：判定函数签名改为 `classify_risk(probability, threshold=0.5)`

- 所有调用点（`backend/app/offline/inference.py:73`、`backend/app/services/thresholds.py:41`）改为传单值。
- 边界归入有缺陷（`>=`），与规格一致。

### 决策 4：迁移中重分级存量预测

```sql
UPDATE prediction SET risk_level = CASE WHEN risk_probability >= :t THEN 'HIGH' ELSE 'LOW' END
```

- `:t` 取全局默认 0.5；仓库自定义阈值无法在纯 SQL 中按仓库取值，迁移后由 `PUT /threshold` 的重分级或重新预测修正。迁移脚本里对每个仓库单独执行一次 `UPDATE`（用 `SELECT id, COALESCE(defect_threshold, 0.5)` 驱动），保证升级后立即自洽。

### 决策 5：前端只保留两个筛选值与两套标签

- `frontend/src/utils/risk.ts`：`DEFECT_THRESHOLD = 0.5`、`RISK_LABELS = { HIGH: "有缺陷", LOW: "无缺陷" }`；`riskLevelOf(probability, threshold)` 返回 `HIGH` / `LOW`。
- `MEDIUM` 类型仍保留（行级可疑度与旧数据渲染用），但筛选下拉只给两项，列表统计改为「有缺陷 / 无缺陷」。
- 评估页阈值编辑器改为单个数字输入（步长 0.01，范围 0.01–0.99），保存后调用新的 `PUT /threshold` 契约。

## Risks / Trade-offs

- [未校准概率在 0.5 上判出的正例过少或过多] → 阈值可按仓库覆盖，评估页直接可改；答辩时用「阈值 0.5、可调」说明。
- [SQLite 与 MySQL 的 `DROP COLUMN` 行为差异] → 统一用 `op.batch_alter_table`，两个方言都会走「建新表-拷贝-改名」。
- [前端仍在别处渲染 MEDIUM] → 列表筛选与统计改为二值后，MEDIUM 只可能来自行级接口；用类型保留 + 文案兜底（未知等级按「无缺陷」灰显）避免崩溃。
- [迁移后旧前端缓存旧契约] → 课程项目单仓部署，前后端同版本发布，不做兼容层。

## Migration Plan

1. 部署前备份数据库（`mysqldump` 或复制 SQLite 文件）。
2. `alembic upgrade head` 执行 0018：加列、回填、按仓库重分级、删旧列。
3. 后端与前端同版本发布；回滚时 `alembic downgrade -1` 重建两列（回填 `threshold_high = defect_threshold`，`threshold_medium = 0.3`），风险等级保持二值（旧代码会把 LOW 正常渲染）。
