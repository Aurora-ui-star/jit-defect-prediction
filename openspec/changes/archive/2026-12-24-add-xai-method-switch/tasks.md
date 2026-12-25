## 1. 归因计算层（`app/offline/explain.py`）

- [x] 1.1 实现 LIME 局部代理归因：扰动采样 + 指数核权重 + 加权岭回归，贡献度换算到概率单位
- [x] 1.2 统一入口增加 `method` 参数（`shap` / `lime`），两种方法共用 `rank_factors` 与 `build_top_factors`
- [x] 1.3 非法 `method` 抛 `ValueError`

## 2. 接口与缓存（`app/api/v1/endpoints/predictions.py`）

- [x] 2.1 `GET /commits/{commit_hash}` 增加 `method: Literal["shap", "lime"] = "shap"`
- [x] 2.2 修复 `_ensure_attribution`：异常改为 `logger.warning(..., exc_info=True)`，并按 D2 只在语义特征集下要求语义向量
- [x] 2.3 按方法缓存到 `prediction.attributions`（JSON），`top_factors` 镜像默认方法结果
- [x] 2.4 识别旧格式缓存（含逐维语义列名）并重算覆盖

## 3. 数据层

- [x] 3.1 `prediction` 增加 `attributions`（JSON，可空）与 alembic 迁移 `0017_prediction_attributions`

## 4. 前端

- [x] 4.1 `fetchCommitDetail` 增加 `method` 参数
- [x] 4.2 提交详情页归因卡片增加 XAI 方法切换（SHAP / LIME），切换后按所选方法重新请求
- [x] 4.3 归因卡片标题旁的角标随所选方法变化，不再固定写 `SHAP`

## 5. 文档与规格一致性

- [ ] 5.1 《产品设计文档》§2.6 补 `method` 查询参数与 `attributions` 缓存字段说明
- [ ] 5.2 在 `docs/本周分工.md` 的 C3 条目下补完成说明（对应验收：无 `s583`、两种方法可出结果）

## 6. 验证

- [x] 6.1 验证 1.1：`tests/test_explain_lime.py` 断言固定随机种子下两次调用结果一致、贡献度维数与特征数一致
- [x] 6.2 验证 1.2：单测断言两种方法的返回条目字段集合完全相同
- [x] 6.3 验证 1.3：单测断言 `explain(method="anchor")` 抛错
- [x] 6.4 验证 2.1：接口测试断言缺省返回与 `method=shap` 一致、`method=lime` 返回同结构、`method=anchor` 返回 422
- [x] 6.5 验证 2.2：单测断言 kamei14 提交仍产出归因、归因失败时详情仍返回 200 且风险因素为空
- [x] 6.6 验证 2.3：接口测试断言先 shap 后 lime 两种结果互不覆盖
- [x] 6.7 验证 2.4：单测断言旧 `top_factors` 被替换为合并后的口径
- [x] 6.8 验证 3.1：`alembic upgrade head` / `downgrade` 在既有库上正反向可执行，既有记录该列为空不受影响
- [x] 6.9 验证 4.1：`CommitDetailPage.test.tsx` 断言切换后发起带 `method=lime` 的请求
- [x] 6.10 验证 4.2：前端用例断言点击 LIME 后发起带 `method=lime` 的请求并渲染新的风险因素
- [x] 6.11 验证 4.3：前端用例断言切换后角标文本变化
- [ ] 6.12 手工走查：对一个已训练仓库的提交分别以 SHAP / LIME 查看解释
