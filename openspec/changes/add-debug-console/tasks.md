
## 1. 后端临时接口

- [ ] 1.1 实现 `GET /api/v1/debug/overview`（特征集统计、标签分布、模型指标、预测分布、语义消融对比）

## 2. 前端临时页面

- [ ] 2.1 实现 `?view=debug&repoId=N` 调试页（消融对比 + 模型指标表 + 特征/标签/预测统计）

## 3. 测试完成后删除

- [ ] 3.1 删除 `backend/app/api/v1/endpoints/debug.py`、`router.py` 中 `debug` 的 import 与 `include_router`、`frontend/src/pages/DebugPage.tsx`、`App.tsx` 的 `debug` 分支与 import、`AppLayout.tsx` 的 `"debug"`，并归档本变更

## 4. 验证

- [ ] 4.1 验证 1.1：对已分析仓库返回 200 且 `ablation.results` 含两种特征集
- [ ] 4.2 验证 2.1：页面能加载并展示上述数据
