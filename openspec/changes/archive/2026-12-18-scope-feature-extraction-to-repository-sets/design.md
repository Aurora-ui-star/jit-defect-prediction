## Context

用户实测发现：仓库 #8（pytest-dev/pytest）在接入时勾选了深度语义，但项目详情仍按 Kamei 14 维展示为「未提取」，分析仍无条件计算 14 维；数据集页也固定展示 14 列，看不到语义向量。代码核查确认：

- `frontend/src/pages/RepositoryListPage.tsx:219` 重接/同步时只传 `url` 与 `max_commits`，后端 `CreateRepositoryRequest.feature_sets` 为 `None`，`backend/app/api/v1/endpoints/repositories.py:176` 把 `_normalize_feature_sets(None)` 的默认值 `["kamei14"]` 无条件写回仓库记录。
- `backend/app/offline/pipeline.py` 的 `_features` 步骤无条件计算 14 维；语义步骤只由 `PipelineConfig.semantic` 与 worker 默认加载的编码器决定，与 `repository.feature_sets` 无关。
- `backend/app/services/sample_browser.py` 的 `SampleRow.features()` 固定读取 14 维；`frontend/src/pages/DatasetPage.tsx` 固定渲染 `featureColumns()`，不读取仓库特征集。
- 仓库 `feature_sets` 只在训练样本过滤（`training_batches._samples_for_feature_set`）中被读取，未贯穿到提取与展示。

## Goals / Non-Goals

本变更统一「特征集 = 提取特征 + 展示列 + 训练口径」：仓库接入时勾选哪些特征原子，就只提取这些原子、按这些原子组装样本、在仓库列表与各页面按这些原子展示，并让数据集页能查看 768 维语义向量。

非目标：不新增特征原子种类；不改 SZZ 标注与标签语义；不重写已训练模型产物；不实现语义向量的分桶分布图；数据集训练暂不支持 `semantic`（上传数据集只有 14 维特征，保持只支持 `kamei14`，返回明确错误）。

## Decisions

1. **原子集合与仓库口径**：`feature_sets` 仍是仓库接口上的列表，保存原子集合 `["kamei14"]`、`["semantic"]` 或 `["kamei14","semantic"]`；也接受历史/简写 `["kamei14+semantic"]`。规范化函数（后端 `_normalize_feature_sets`，前端 `featureSetChoicesFor`）必须把 `kamei14+semantic` 展开为两个原子，去重、保持顺序、至少一个。管线派生一个「组合口径」：两个原子都有记 `kamei14+semantic`，否则记单原子，沿用 `PipelineConfig.feature_set` 与 `FeatureVector.feature_set` 的现有枚举。
2. **提取按需执行**：`needs_kamei = "kamei14" in atoms`，`needs_semantic = "semantic" in atoms`。`_features` 只在 `needs_kamei` 时运行，`_semantic` 只在 `needs_semantic` 时运行；worker 在 `needs_semantic` 为假时不加载 CodeBERT，仓库仅勾选 `kamei14` 时不再触碰语义编码器；仅勾选 `semantic` 时分析成功与否只看语义向量，不再要求或写入 14 维。
3. **一条特征记录的原子合并**：`save_features` 写入时保留该提交既有向量中已存在的原子，并把 `feature_set` 更新为已有原子 ∪ 本次写入原子的组合（已有 14 维 + 新写语义 → `kamei14+semantic`；不把已有 14 维抹成 NULL）。读取仍按 `feature_set` 判断可用性，`list_by_repository(include_superset=True)` 只允许 `kamei14` 读取同时具备 14 维的记录；`semantic` 只匹配 `semantic`/`kamei14+semantic` 语义向量存在的记录；`kamei14+semantic` 要求两者都存在。
4. **样本与训练特征矩阵**：`assemble_samples` 与 `training_data_from_samples` 按目标特征集取特征：`kamei14` 取 14 维，`semantic` 取 `s0…s767`（`semantic_dim` 来自编码器/模型配置，缺省 768），`kamei14+semantic` 取两者拼接。仅语义样本允许 `features` 为空但 `semantic_vector` 非空；训练/预测请求的 `feature_set` 必须是仓库 `feature_sets` 的子集，否则返回 `TRAIN_CONFIG_INVALID` 类可读错误。worker 训练与预测从仓库特征集派生，不再无条件用 `kamei14`/`kamei14+semantic`。数据集训练只支持 `kamei14`，传 `semantic` 时返回明确错误。
5. **重复接入保护**：`register_repository`/`create_repository` 在请求未传 `feature_sets` 时复用已有仓库记录的 `feature_sets`，仅新建仓库使用默认 `["kamei14"]`；显式传入且与现有不同则更新并重新排队分析。前端同步/重接请求必须带上当前仓库的 `feature_sets`（列表页从 `repo.feature_sets` 取）。仓库列表增加「特征集」列，用 `featureSetLabel` 映射三种取值，历史缺失按 `kamei14`。
6. **样本浏览与语义展示**：`GET /repositories/{id}/samples` 明确接受 `feature_set`，响应每条样本增加 `feature_set` 与 `semantic_vector`（仅当所选特征集需要语义且向量存在时返回 768 维数组，否则 `null`），`features` 按所选特征集给列（`semantic` 时为空对象或 `s0…s767` 的摘要，语义向量走 `semantic_vector`）；`sample-stats` 同样接受 `feature_set` 并按所选口径统计。数据集页的特征集来自 URL 状态（`consoleState.featureSet`）与仓库可选集合的交集，切换时重置分页并重查样本/统计/清洗/分布/导出；表格按特征集渲染：仅 14 维显示 14 列，仅语义显示「查看语义向量（768 维）」入口（Modal/Drawer 以网格展示全部 768 个维度值），组合两者都显示；仅语义仓库隐藏 14 维分布选择器并显示说明；清洗提示文案按所选原子动态化。
7. **清洗、导出与分布适配**：清洗步骤（去重、缺失、冲突）按所选特征集原子判定：`kamei14` 用 14 维，`semantic` 用 768 维语义向量（向量完全相同视为重复），`kamei14+semantic` 用拼接键。`POST /repositories/{id}/clean` 接受 `feature_set` 并记录到返回；`GET /feature-distribution` 仅支持 14 维特征，请求的 feature 不属于所选特征集时返回可读错误，前端在 semantic-only 时不调用。`GET /repositories/{id}/samples/export` 支持 `feature_set=semantic`（导出 `s0…s767`）与组合（14 列 + 768 列）；仓库无该特征集数据时导出空表头或明确提示。
8. **其它页面联动**：训练页仅显示仓库可选特征集并随仓库变化重置选择；评估页、模型管理页、预测页、风险列表与提交详情按模型的 `feature_set` 用统一中文标签展示，提交详情在仅语义模型下不硬编码「14 维特征证据」，改为展示特征集与语义向量已提取说明；预测批量接口按模型 `feature_set` 取对应输入（后端 `_predicting` 与 `run_prediction` 读取模型 `feature_set`，semantic-only 模型用语义向量，kamei14 用 14 维，组合用拼接）。
9. **历史数据兼容**：已有 `feature_vector.feature_set` 为 NULL/缺失时按 `kamei14` 处理；对已按 `kamei14` 分析且后来改为 `kamei14+semantic` 的仓库，重跑分析时 `_semantic` 只补语义向量并合并到既有记录，不重算/不丢失 14 维；不新增数据库迁移（列已存在），仅在查询/写入侧修正。
10. **测试与证据**：后端覆盖三种特征集提取、仅语义样本组装/训练/预测、取消语义时不加载编码器、重复接入保留/更新特征集、清洗与导出按特征集、语义模型预测；前端覆盖仓库列表特征集列、同步请求带 feature_sets、数据集页三视图与语义向量查看、切换重置、仅语义隐藏分布、训练页仅可选特征集；保留原有 14 维/混合特征集回归用例。

## Risks / Trade-offs

- 768 维语义向量随样本列表返回会增加响应体（每行约 6–8 KB，20 行约 150 KB），只在所选特征集需要语义时返回，并对样本分页保持可控。
- 仅语义特征集下不能使用 14 维特征分布图和依赖 14 维的可视化，需在页面上明确说明而不是报错；需要新增语义模型预测/归因适配测试以防遗漏。
- worker 默认加载 CodeBERT 的历史行为被束到 `needs_semantic`，若仓库勾选语义但本机缺少模型/网络，任务应按既有失败策略失败并说明，不影响仅 14 维仓库。
- 重复接入不传 feature_sets 时保留旧值，旧客户端无法通过省略字段重置为 kamei14；显式传 `["kamei14"]` 仍可更新，属预期。
