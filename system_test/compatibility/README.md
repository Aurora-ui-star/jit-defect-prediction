# 兼容性测试说明（system_test/compatibility）

## 范围与方法

- 浏览器：Chrome 159.0.8154.59、Edge 158.0.4370.61、Firefox 159.0（版本取自 `summary.json`）。
- 被测页面 5 个：仓库管理、数据集、模型训练、风险提交、趋势概览。
- 运行形态：`npm run build` 产物由 `serve_dist.py` 托管在 `http://127.0.0.1:4180`，`/api` 反向代理到后端 `http://127.0.0.1:8001`，与生产部署形态一致（同一份静态产物 + 同源 API）。
- 执行脚本：`run_compatibility.py`（Playwright，逐浏览器截图并记录页面标题与控制台错误），产物在 `screenshots/<browser>/`，汇总在 `summary.json`。

## 结论

| 浏览器 | 页面数 | 标题正确 | 截图 | 控制台错误 |
|---|---|---|---|---|
| Chrome 159 | 5 | 5/5 | 5 张 | 2 条 409 |
| Edge 158 | 5 | 5/5 | 5 张 | 2 条 409 |
| Firefox 159 | 5 | 5/5 | 5 张 | 0 条 |

三款浏览器渲染一致：侧栏、卡片、表格、图表、弹层均无错位或内容截断，未出现脚本兼容性报错（无 `SyntaxError`、`TypeError` 一类错误）。

## 关于 2 条 409 控制台错误

报错内容为 `Failed to load resource: the server responded with a status of 409 (Conflict)`，对应接口：

```
GET /api/v1/repositories/2/predictions          -> 409 PREDICTION_NOT_READY
GET /api/v1/repositories/2/risk-distribution    -> 409 PREDICTION_NOT_READY
```

这是**业务预期行为**，不是兼容性缺陷：用例选的隔离测试库 `jit_systest` 中的仓库 #2（`pallets/click`）尚未产出预测，后端按设计返回 409 + `PREDICTION_NOT_READY`，前端在该状态下展示「预测结果尚未生成」的空态提示而不是崩溃。

判定依据：

1. 同样请求在已产出预测的仓库（#3、#4、#5）返回 200；
2. 三款浏览器行为完全相同，Firefox 未上报是因为其控制台策略不把 4xx 计为 error，与渲染无关；
3. 空态页面截图（`screenshots/<browser>/risk.png`）显示的是完整的空态卡片，不是白屏或错误堆栈。

若要消除这两条日志，可把兼容性用例的默认仓库改为 #5（import httpie/cli，已训练、有预测），页面数据更完整。本 Sprint 保持现状并在报告中说明，避免再触发一次重建测试库的连锁影响。

## 复现命令

```powershell
cd E:\软件开发实训\frontend
npm run build
cd ..\system_test\compatibility
python serve_dist.py            # 4180，代理 /api -> 8001
python run_compatibility.py     # 三浏览器 × 5 页面截图 + summary.json
```
