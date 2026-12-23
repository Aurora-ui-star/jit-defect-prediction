# Proposal: 支持未标注仓库的跳过标注分析与预测

## Why

当前所有仓库接入后都会自动执行 SZZ 缺陷标注，系统缺少「只做特征提取、不做缺陷标注」的分析方式，导致不需要标签或标签质量不可靠的仓库无法只产出特征供已有模型预测。预测页「未标注仓库」数据来源也没有可验证的筛选口径，无法确认一个仓库确实没有标签。

## What Changes

- 仓库接入支持可选的「跳过 SZZ 标注」：勾选后离线分析仍执行克隆、提交解析、特征提取等阶段，但跳过 SZZ 标注，提交的缺陷引入标记保持为空；默认仍执行 SZZ 标注。已有仓库重复接入且未显式指定该字段时保留既有设置。
- 仓库列表与详情返回 `skip_labeling` 与 `labeled_commits`（已标注提交数），供前端识别未标注仓库。
- 预测页「未标注仓库」数据来源只列出 `labeled_commits` 为 0 的仓库；没有符合条件的仓库时显示空态指引并禁用发起预测。
- 跳过标注的仓库可直接用已有本仓库模型、全局模型或其他仓库模型发起预测。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `repository-analysis`: 新增「跳过 SZZ 标注的仓库分析」需求，定义跳过标注的接入参数、分析阶段行为与仓库列表/详情透出字段。
- `prediction-explanation`: 新增「未标注仓库的预测」需求，明确预测只依赖特征与模型、不要求仓库存在缺陷标签。
- `web-console`: 新增「未标注仓库的预测入口」需求，定义仓库接入开关、预测页未标注仓库筛选与空态。

## Impact

- 后端：`backend/app/models/repository.py` 新增 `skip_labeling` 列；新增 Alembic 迁移 `0033_repository_skip_labeling`；`backend/app/services/repository.py`、`backend/app/api/v1/endpoints/repositories.py`、`backend/app/offline/pipeline.py`。
- 前端：`frontend/src/api/types.ts`、`frontend/src/api/repositories.ts`、`frontend/src/components/RepositoryForm.tsx`、`frontend/src/pages/RepositoryListPage.tsx`、`frontend/src/pages/PredictPage.tsx`。
- 测试：后端仓库接入/管线/预测接口测试；前端 RepositoryForm 与 PredictPage 测试。
- 不涉及新依赖与外部服务；数据库迁移为新增可空默认值列，对既有数据向后兼容。
