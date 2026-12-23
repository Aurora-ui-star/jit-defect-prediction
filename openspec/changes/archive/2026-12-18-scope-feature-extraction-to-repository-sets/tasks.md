## 1. 仓库特征集口径与接入修复

- [x] 1.1 修复重复接入覆盖：`register_repository`/`create_repository` 在 `feature_sets` 未传时复用已有仓库特征集，仅新建用默认 `kamei14`；显式传入变化时更新并重排分析。
- [x] 1.2 `frontend/src/pages/RepositoryListPage.tsx` 的同步/重接请求带上当前 `repo.feature_sets`；`createRepository` 调用参数类型对齐。
- [x] 1.3 `RepositoryTable` 增加「特征集」列并用 `featureSetLabel` 展示（语义、14 维、组合），缺失按 `kamei14`；更新相关 `.test.tsx`。
- [x] 1.4 后端补重复接入保留/显式更新特征的测试；前端补仓库列表与同步请求测试。

## 2. 后端按仓库特征集提取

- [x] 2.1 新增特征原子解析工具（展开 `kamei14+semantic`、去重保序、`needs_kamei`/`needs_semantic`/组合口径），前后端共享语义一致。
- [x] 2.2 `offline/pipeline.py` 按 `repository.feature_sets` 派生 `PipelineConfig`：`_features` 仅在需要 14 维时运行，`_semantic` 仅在需要语义时运行；`needs_semantic` 为假时不加载/不调用编码器，仅语义仓库不要求 14 维。
- [x] 2.3 `offline/persist.py` 的 `save_features` 合并已有原子与本次写入原子的 `feature_set`；支持 14 维、语义、组合三种写入；不丢失已有特征。
- [x] 2.4 `offline/samples.py` 与 `offline/training.py` 支持按特征集取特征：`semantic` 用 `s0…s767`，仅语义样本允许 14 维为空，`kamei14+semantic` 拼接。
- [x] 2.5 `training_batches`/`pipeline._training` 校验训练 `feature_set` 属于仓库 `feature_sets`，否则返回可读错误；数据集训练传 `semantic` 返回明确不支持错误。
- [x] 2.6 `pipeline._training` 按选择特征集训练并写 `ModelRun.feature_set`；`_predicting` 与 `prediction_run.run_prediction` 按模型 `feature_set` 组装 14 维/语义/组合输入。
- [x] 2.7 新增离线管线测试：仅 14 维不创建语义向量/不加载编码器、仅语义无 14 维、组合两种原子、在已有 14 维记录上补语义保持两者、仅语义训练与预测。

## 3. 样本查询、清洗、分布与导出接口适配

- [x] 3.1 `sample_browser.list_samples`/`sample_stats` 接受 `feature_set`，返回 `feature_set` 与 `semantic_vector`（仅需要语义且存在时返回 768 维数组），`features` 按所选特征集给出。
- [x] 3.2 `cleaning.py` 的去重/缺失/冲突判定按所选特征集原子运行（语义用 768 维键），`POST /repositories/{id}/clean` 接受 `feature_set` 并在返回中携带。
- [x] 3.3 `GET /feature-distribution` 校验 feature 属于所选特征集；仅语义仓库不调用/不返回 14 维分布并给出可读说明。
- [x] 3.4 `GET /repositories/{id}/samples/export` 支持 `feature_set=semantic`（列 `s0…s767`）与组合模式（14 列 + 768 列），保持提交信息与标签列。
- [x] 3.5 后端补样本浏览/统计/清洗/导出/分布接口测试，覆盖三种特征集与非法值错误。

## 4. 前端数据集页与语义内容展示

- [x] 4.1 `api/samples.ts` 增加 `semantic` 特征集类型、`semantic_vector` 字段与 `clean`/`features` 的 `feature_set` 参数；相关 API 类型更新。
- [x] 4.2 `DatasetPage.tsx` 特征集取自 URL 状态并与仓库可选集合求交；切换特征集重置分页并重查样本、统计、清洗、分布与导出。
- [x] 4.3 样本表按特征集渲染列：`kamei14` 显示 14 列；`semantic` 隐藏 14 列并提供「查看语义向量（768 维）」入口，打开后用表格/网格查看完整维度值；组合显示 14 列与语义入口。
- [x] 4.4 仅语义仓库隐藏 14 维特征分布选择器并给出说明；清洗选项提示与行为按所选特征集动态适配。
- [x] 4.5 前端补 DatasetPage 测试：三种特征集视图、语义向量查看、切换重置、仅语义隐藏分布、导出与清洗带 feature_set；保留 14 维回归。

## 5. 其它页面联动与口径统一

- [x] 5.1 训练页只展示仓库 `feature_sets` 允许的特征集，切换仓库后重置不合法的选择，并提交选定特征集；仅语义仓库可训练语义模型。
- [x] 5.2 评估页/模型管理页/预测页/风险列表用统一 `featureSetLabel` 展示模型特征集（语义/14 维/组合）；预测请求/结果对语义与组合模型正常。
- [x] 5.3 提交详情与归因页不再硬编码「14 维特征证据」：按模型/仓库特征集展示 14 维或 768 维语义说明；必要时调整后端响应与测试。
- [x] 5.4 全仓库排查固定 `kamei14`/14 列/`FEATURE_NAMES` 的页面与文案并修正或说明（grep 结果逐项处理）。

## 6. 验证与收尾

- [x] 6.1 后端全量 `pytest` 通过；`ruff check . --no-cache` 与 `ruff format --check` 通过。
- [x] 6.2 前端 `vitest run`、`eslint .`、`tsc -b`、`npm run build` 通过。
- [x] 6.3 手工/接口验证三种特征集仓库：接入、列表特征集列、数据集页语义向量、切换刷新、语义模型预测、组合特征集导出；记录证据（见 `verification.md`、`evidence/`）。
- [x] 6.4 `openspec validate scope-feature-extraction-to-repository-sets --strict` 通过并归档（用户确认提交前）。
