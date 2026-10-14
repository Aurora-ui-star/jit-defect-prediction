## 1. 工程脚手架与基线

- [x] 1.1 建立 backend/ 工程（pyproject、分层目录、配置加载），验证：`ruff check .` 与 `ruff format --check .` 通过，`pytest -q` 可正常启动
- [x] 1.2 建立 frontend/ 工程（Vite + React + TypeScript + ESLint），验证：`npm run lint` 与 `npm run build` 均通过
- [x] 1.4 建立 Alembic 迁移骨架，验证：`alembic upgrade head` 成功并生成版本表
- [x] 1.5 确认 CI 对 backend/ 与 frontend/ 的检查自动生效（现有 ci.yml 的探测分支），验证：提交一个 PR 后 CI 三个作业全部执行且通过

## 2. 数据层与领域模型

- [x] 2.1 编写 5 张表的 Alembic 迁移（repository / commit / feature_vector / model_run / prediction），验证：迁移后表与字段同《产品设计文档》「数据库表的设计」逐项一致
- [x] 2.2 为 repository.url、commit(仓库+提交哈希)、feature_vector.commit_id、prediction(提交+模型) 建立唯一约束，验证：单测中重复插入被数据库拒绝
- [x] 2.3 为 commit.committed_at 与 prediction.risk_probability 建立索引，验证：迁移包含索引且查询计划命中
- [x] 2.4 建立 SQLAlchemy 模型与仓储层，验证：单测覆盖各实体的增删改查
- [x] 2.5 新增 dataset 表（公开数据集登记），验证：迁移后表与字段同设计文档「（6）dataset」逐项一致
- [x] 2.6 为 commit 增加 defect_type、为 feature_vector 增加 feature_set 与 semantic_vector，验证：迁移包含新增列且既有数据不受影响
