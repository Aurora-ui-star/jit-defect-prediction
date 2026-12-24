## 1. 后端数据模型与仓库接口

- [x] 1.1 `Repository` 新增 `skip_labeling` 布列并新建迁移 `0033_repository_skip_labeling`，验证 `alembic heads` 为单头且 SQLite 升降级可用
- [x] 1.2 `register_repository` 与接入接口支持 `skip_labeling`（新建默认 false、已有仓库未显式传入时保留原值），补 `backend/tests/test_repositories.py` 用例验证
- [x] 1.3 仓库列表与详情 payload 返回 `skip_labeling` 与 `labeled_commits`，补 `backend/tests/test_api_repositories.py` 用例验证

## 2. 离线分析管线

- [x] 2.1 `PipelineConfig` 增加 `labeling` 开关并在 `run_pipeline`/`default_steps` 中按仓库 `skip_labeling` 跳过标注阶段，验证跳过标注后提交解析成功且标签全空、特征已写入
- [x] 2.2 验证跳过标注的仓库样本为空时任务正常完成（DONE）且不创建模型，补管线测试（worker 复用同一 `run_pipeline`）

## 3. 预测服务与前端

- [x] 3.1 补后端用例验证跳过标注仓库可发起预测（`POST /predictions/run` 成功写入预测且无标签依赖）
- [x] 3.2 前端 `Repository`/`CreateRepositoryRequest` 类型、接入表单开关与列表提交逻辑接入 `skip_labeling`，补 `RepositoryForm.test.tsx` 用例
- [x] 3.3 预测页「未标注仓库」按 `labeled_commits === 0` 过滤，空态提示并禁用发起预测，补 `PredictPage.test.tsx` 用例

## 4. 回归验证

- [x] 4.1 后端 `pytest`、`ruff check . --no-cache`、`ruff format --check . --no-cache` 全部通过
- [x] 4.2 前端 `npx vitest run`、`npx eslint .`、`npm run build` 全部通过
- [x] 4.3 `openspec validate add-unlabeled-repo-prediction --strict` 与 `openspec validate --all` 通过
