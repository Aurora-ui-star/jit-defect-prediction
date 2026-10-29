## 7. 接口与在线服务

- [x] 7.16 实现仓库移除接口（`DELETE /api/v1/repositories/{id}`），验证：接口测试覆盖正常删除、不存在仓库（`REPOSITORY_NOT_FOUND`）、分析中拒绝（`REPO_ALREADY_ANALYZING`）、派生数据被彻底清除、不影响其它仓库
  - 实现见 `app/api/v1/endpoints/repositories.py::delete_repository` 与 `app/services/repository.py::remove_repository`，测试见 `tests/test_api_repository_removal.py`（9 项）。
  - 级联删除由 `RepositoryRepo.delete_with_children` 显式按 prediction → feature_vector → commit → repository 顺序执行：SQLite 默认 `PRAGMA foreign_keys=0`，模型上的 `ondelete="CASCADE"` 在本地与测试环境不触发。子查询用 SQL 子句而非 id 列表，避免超过 SQLite 的变量个数上限。
- [x] 7.17 删除时清理本地克隆目录（`work_dir/<id>`），验证：单测断言目录被移除，且目录不存在时不报错
  - `work_dir` 默认值从 `app.offline.worker.DEFAULT_WORK_DIR` 延迟导入——克隆目录由 worker 定义，service 里写第二份路径迟早会漂移。

## 8. 可视化前端

- [x] 8.12 仓库管理页「移除」按钮改为可用并加二次确认，验证：手工走查确认后可删除、取消则不变；删除的是当前选中仓库时界面回到未选择状态
  - 确认框给出仓库地址与将删除的提交数/高风险数，0 的项不出现；成功提示「已移除 owner/repo，同时清除了 N 条提交、M 条预测」。
  - 分析中的行按钮保持禁用并给出 title 提示；后端若因竞争返回 `REPO_ALREADY_ANALYZING`，提示「刚开始分析」而不是抛错误码。
  - 测试见 `src/pages/RepositoryListPage.remove.test.tsx`（10 项）与 `src/utils/repositories.test.ts`（`repoSlug` / `removalSummary` 各 3-4 项）。
