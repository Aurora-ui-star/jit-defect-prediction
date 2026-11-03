## Why

《项目要求》附图 1 九宫格的第 ②③ 格分别是「缺陷数据收集（指定仓库、展示收集好的数据集、存进数据库、可导出）」与「数据清洗与预处理（删重复、处理缺失、删不一致、归一化，并能看每步前后变化）」。当前系统**两格都立不住**：

- 采集与导出有，但**样本无法在界面上查看**——`GET /repositories/{id}/samples` 不存在（实测 404），只能查库或下载 CSV；
- 清洗**完全没有**：特征缺失默认填 0、重复只靠唯一约束、归一化藏在模型内部，用户既不能选择清洗步骤，也看不到清洗前后的差别；
- SZZ 标注链路**不可见**：库里存了「是否引入缺陷」，但界面上看不到「哪次修复提交回溯出了它」，评审员无法验证标签可信度；
- 数据集导入入口（PR #44 的 `DatasetImportCard`）暂时挂在仓库管理页底部，与「数据集」这个概念不在一处。

本变更把这三件事合到**一个数据集页**里，并配套定义后端接口契约。契约由前端按本规格先行实现，后端按本规格对齐——**两边以本文件为唯一依据，改字段名先改这里**。

## What Changes

- 向 `repository-analysis` 能力域**新增**三项需求：样本集查询与统计、样本清洗、SZZ 标注溯源。
- 向 `web-console` 能力域**新增**一项需求：数据集页（样本浏览、统计、清洗对比、标注溯源、导入入口）。
- **新增接口 7 个**（契约见 `design.md`「接口契约」节）：
  - `GET /repositories/{id}/samples`
  - `GET /repositories/{id}/sample-stats`
  - `GET /repositories/{id}/feature-distribution`
  - `POST /repositories/{id}/clean`
  - `GET /commits/{hash}/szz`
  - `GET /repositories/{id}/label-stats`
  - `GET /commits/{hash}/diff`
- 清洗操作**可选**：用户在页面上勾选要去重 / 去缺失 / 去不一致，后端按勾选执行，并把清洗前后的计数写入库，供页面画对比。
- 把 `DatasetImportCard` 从仓库管理页迁到数据集页。

## Capabilities

### New Capabilities
- 无

### Modified Capabilities
- `repository-analysis`: 新增「样本集查询与统计」「样本清洗」「SZZ 标注溯源」三项需求
- `web-console`: 新增「数据集页」需求

## Impact

- **对外接口清单由 12 个扩展到 19 个**，《产品设计文档》的接口清单与详细设计需同步（2.16~2.22）。
- **新增 1 张表**：`cleaning_run`（记录每次清洗的选项与前后计数），数据库表由 8 张（含本周期另立的 `user`/`user_setting`）扩到 9 张。
  > 若与 `add-auth-and-console-shell` 并行，以其为基线计：6 → 8 → 9。
- 前端新增 `DatasetPage`（替换现有占位骨架）与 `api/samples.ts`；`DatasetImportCard` 的挂载位置从仓库页迁到数据集页。
- 依赖：`repository_id` 维度的样本已存在于 `feature_vector` 表，**不新增数据采集逻辑**；SZZ 溯源读取 `commit` 表既有字段 `is_defect_introducing` 与 `defect_type`。
- 与 `add-defect-localization`（API-09）共用 `changed_lines` 的语义，不重复定义。
- 归档顺序：本变更**追加**到既有 `repository-analysis` 与 `web-console` 能力域，须在 `establish-jit-core-specs` 归档之后归档。
