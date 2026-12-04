## 1. 后端排序

- [x] 1.1 `PredictionRepo` 增加 `effort_aware` 排序表达式：`risk_probability / sqrt(COALESCE(f5_la,0) + COALESCE(f6_ld,0) + 1)`，按模型特征集 join `feature_vector`，验证：单测断言改动大、概率高的提交排到改动小、概率略低的提交之后
- [x] 1.2 `page_by_repository` / `list_all_by_repository` 接受 `feature_set`，列表与导出共用同一排序，验证：同一仓库同一筛选下两者顺序一致
- [x] 1.3 `services/prediction.py` 的 `VALID_SORTS` 与 `services/risk_export.py` 透传新排序，验证：接口测试断言 `sort=effort_aware` 返回成功且顺序符合公式
- [x] 1.4 接口枚举 `SortLiteral` 增加 `effort_aware`，非法值仍返回 422，验证：接口测试覆盖合法与非法取值

## 2. 前端

- [x] 2.1 `RiskSort` 增加 `effort_aware`，排序下拉增加「审查效率降序」，验证：页面用例断言选项渲染与选中后 URL 带 `sort=effort_aware`
- [x] 2.2 URL 状态解析支持 `effort_aware`，详情返回后排序不丢，验证：consoleState 用例断言 round-trip

## 3. 测试

- [x] 3.1 后端新增用例：构造两次提交，概率 0.9/改动 1000 行 与 0.5/改动 1 行，断言 `effort_aware` 下后者排前
- [x] 3.2 后端回归：默认 `risk_desc`、`time_desc` 结果不变
- [x] 3.3 前端 `npx vitest run`、`npm run lint`、`npm run build` 全绿；后端 `pytest` 全绿

## 4. 文档与验证

- [x] 4.1 在风险列表页排序控件旁说明「审查效率模式看 Popt / Recall@20%LOC，不看 AUC」，验证：页面文案可见
- [x] 4.2 手工验证：同一仓库分别用两种排序，确认顺序变化且导出顺序与页面一致，输出走查记录
