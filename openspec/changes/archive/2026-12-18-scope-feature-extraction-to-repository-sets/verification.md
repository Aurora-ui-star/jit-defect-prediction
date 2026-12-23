# 验证记录：特征集口径统一改造

本文件记录 `scope-feature-extraction-to-repository-sets` 的实现验证证据。验证日期 2026-12-17/18（本机 Windows 11，Python 3.13.3，Node 24）。

## 1. 后端全量门禁

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 后端测试 | `backend/.venv/Scripts/python.exe -m pytest -q` | 全部通过（exit 0） |
| 静态检查 | `ruff check . --no-cache` | All checks passed |
| 格式检查 | `ruff format --check . --no-cache` | 236 files already formatted |

覆盖的新增后端测试（摘要）：

- `tests/test_api_repositories.py`：重复接入未传 `feature_sets` 时保留原值，显式传值会更新并重排分析。
- `tests/test_api_samples_export.py`：仅 14 维、仅语义（`s0…s767`）、组合（14 维 + `s*`）、列尾 `feature_set` 列、非法 `feature_set` 拒绝。
- `tests/test_api_cleaning.py`：语义口径的 sample-stats / samples / 清洗 / 分布；非法 14 维特征名在语义口径被拒。
- `tests/test_service_dataset_model.py`：公开数据集训练拒绝语义/组合特征集并给出明确错误。
- `tests/test_offline_pipeline.py` / `tests/test_offline_pipeline_training.py` / `tests/test_offline_worker_cli.py`：按仓库特征集派生管线配置、仅语义无需 14 维与编码器懒加载、组合特征集、仅语义训练与预测、缺少编码器时的失败阶段。
- `tests/test_offline_persistence.py` / `tests/test_offline_samples.py` / `tests/test_offline_training.py`：`save_features` 原子合并、语义/组合特征名、样本装配合集。
- `tests/test_api_prediction_run.py` / `tests/test_api_predictions.py`：仅语义与组合模型的预测输入组装、跳过缺特征样本。

## 2. 前端全量门禁

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 测试 | `npx vitest run --testTimeout=60000` | 55 files / 472 tests passed |
| 静态检查 | `npx eslint .` | 退出码 0，无报错 |
| 类型检查 | `npx tsc -b` | 退出码 0 |
| 构建 | `npm run build` | 成功（9.08s，仅既有 chunk 体积告警） |

前端新增/更新用例覆盖：

- `src/pages/RepositoryListPage.test.tsx`：仓库表格展示「特征集」列（语义/14 维/组合）；同步请求带上当前 `feature_sets`。
- `src/pages/DatasetPage.test.tsx`：语义仓库只显示语义入口（不显示 14 维列，点击打开 768 维视图）；组合仓库同时显示 14 维列与语义入口；多特征集仓库切换特征集后重置分页并按 `feature_set` 重查样本、统计、清洗与分布；单特征集时只读提示。
- `src/api/samples.test.ts`：样本/分布/清洗接口按所选 `feature_set` 传参。
- 既有特征集标签测试更新为统一 `featureSetLabel` 文案（`Kamei 14 维` / `代码语义` / `Kamei 14 维 + 代码语义`）。

## 3. 三种特征集接口级验证

可复现脚本：`evidence/verify_feature_sets.py`（通过 FastAPI TestClient 在 SQLite 内存库运行，不接触开发库）。

```bash
E:\软件开发实训\backend\.venv\Scripts\python.exe openspec\changes\scope-feature-extraction-to-repository-sets\evidence\verify_feature_sets.py
```

原始结果：`evidence/verify-feature-sets.json`。验证点：

1. **接入与复用**：以 `feature_sets=["semantic"]` 接入仓库返回 `["semantic"]`；同 URL 再次接入且未传 `feature_sets` 时返回结果仍为 `["semantic"]`。
2. **样本浏览与统计**：`GET /sample-stats?feature_set=semantic` 返回 `feature_set=semantic`、样本数为 2；`GET /samples?feature_set=semantic` 每条 `features` 键为 `s0..s3`（验证脚本注入 4 维向量），`semantic_vector` 为 `[0.1,0.2,0.3,0.4]`。
3. **分布与清洗**：`GET /feature-distribution?feature=s0&feature_set=semantic` 返回可用分箱；`POST /clean {"steps":["dedupe"],"feature_set":"semantic"}` 返回 `feature_set=semantic`，清洗前后总数 2 → 1。
4. **导出**：`GET /samples/export?feature_set=semantic` 列为 `commit_hash,author,committed_at,is_defect_introducing,defect_type,s0..s3,feature_set`，无 `f1_ns` 等 14 维列，行数头 `X-Sample-Count=2`；组合仓库导出列为 `f1_ns…f14_nuc,s0,s1,feature_set`。
5. **语义模型预测**：为仅语义仓库创建 `ModelRun(feature_set="semantic")` 并调用 `POST /predictions/run`，输出 `predicted=1, skipped=0`（用假加载器验证输入组装路径；不依赖真实模型产物）。
6. **组合特征集接入**：`feature_sets=["kamei14","semantic"]` 返回 `["kamei14","semantic"]`，组合导出同时含 14 维与语义列。

## 4. 前端页面对应证据

接口脚本验证后端行为；页面呈现由前端 Vitest 渲染真实组件验证（jsdom 渲染实际 `DatasetPage` / `RepositoryListPage` / `CommitDetailPage`，断言 DOM）：

- 仓库列表「特征集」列与同步传参：`RepositoryListPage.test.tsx` 的「特征集口径」用例。
- 数据集页语义向量查看（点击按钮打开 768 项网格）、组合视图、仅语义隐藏 14 维列：`DatasetPage.test.tsx` 的「数据集页 —— 特征集与语义向量」用例。
- 提交详情按模型特征集展示 14 维表或语义向量：`CommitDetailPage.test.tsx`。
- 训练页只展示仓库可选特征集：`TrainingPage.test.tsx`。

## 5. 未覆盖与说明

- 未在开发库（MySQL）上重新跑真实大仓库的离线 worker 分析；提取阶段逻辑由离线管线测试（含真实 `fit`/`train_all` 的轻量样本）与上述 TestClient 脚本覆盖。
- 验证脚本使用 4 维语义向量以缩短输出；真实模型为 768 维（`s0…s767`），列数量由 `tests/test_api_samples_export.py` 与前端 `DatasetPage.test.tsx` 的 768 维网格用例覆盖。
- 公开数据集训练不支持语义特征集，返回 `TRAIN_CONFIG_INVALID` 明确错误（测试覆盖）。
