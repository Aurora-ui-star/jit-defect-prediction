# 系统测试执行进度

> 由自动化脚本与人工执行共同更新。每完成一个阶段追加一行；异常当场记录，不事后补写。

## 环境

| 项 | 值 |
| --- | --- |
| 隔离库 | MySQL `jit_systest`（迁移至 `0033_repository_skip_labeling`） |
| 后端 | `http://127.0.0.1:8001`（压测时 `uvicorn --workers 4`）；UI 用 `serve_dist.py` 反代到 8001 |
| worker | `python -m app.offline.worker --poll 3`，GitHub 走本机代理 7897 |
| 账号 | `demo / demo123456`（仅存在于隔离库） |
| 数据目录 | `data/models`、`data/repos`（演示数据已备份为 `*.demo_bak`，测试结束后还原） |
| 浏览器 | Chrome 159.0.8154.59（Chrome for Testing）、Edge 158.0.4370.61、Firefox 159.0（Playwright） |

## 批次记录

| 批次 | 场景 | 参数 | 起止 | 耗时 | 结果 |
| --- | --- | --- | --- | --- | --- |
| R1 | loguru 首次分析 | 上限 500 | 23:45:53 → 23:49:13 | 3m20s | DONE 500/500 |
| R2 | httpie/cli 首次分析 | 上限 1500 | 23:50:19 → 23:56:39 | 6m20s（380s） | DONE 1500/1500 |
| R3 | psf/requests 首次分析 | 上限 3000（实得 2671） | 23:56:38 → 00:07:46 | 11m08s（668s） | DONE 2671/2671 |
| D | 四仓库并发接入 | click 1000 / flask 800 / tqdm 800 / black 600 | 02:2x → 03:0x | 1,132 次采样 | 严格 FIFO，无任务重叠与丢失 |

## 阶段耗时对比

| 阶段 | R2（1500） | R3（2671） | 单位耗时（R3） |
| --- | --- | --- | --- |
| QUEUED 等待 | — | 5s | — |
| CLONE | 3s | 35s | 13ms/提交 |
| PARSE | 94s | 148s | 55ms/提交 |
| LABEL（SZZ） | 33s | 26s | 10ms/提交 |
| FEATURE | 12s | 15s | 6ms/提交 |
| SEMANTIC | 232s | 439s | 164ms/提交 |
| 合计 | 380s | 668s | 250ms/提交 |

吞吐：R2 ≈ 3.95 提交/秒，R3 ≈ 4.00 提交/秒——规模从 1500 到 2671 基本线性，没有明显的退化拐点。
语义编码稳定占 61%–66%，是优化第一优先级；解析占 22%–25%，第二优先级。

## 并发接入（D）

| 仓库 | 提交数 | 总耗时 | 排队等待 | 执行耗时 |
| --- | --- | --- | --- | --- |
| #4 pallets/click | 1,000 | 274s | 0s | 274s |
| #5 pallets/flask | 800 | 571s | 277s | 294s |
| #6 tqdm/tqdm | 800 | 695s | 575s | 120s |
| #7 psf/black | 600 | 890s | 698s | 192s |

同一时刻只有一个仓库处于 RUNNING，队列严格 FIFO，1,132 次采样无重叠、无任务丢失；worker 峰值内存 1,541MB。

## 性能（Locust 2.48.0，4 worker 部署）

| 场景 | 并发 | 请求数 | 失败 | 中位 | P95 | 最大 | 吞吐 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| L1 | 10 | 419 | 0 | 82ms | 650ms | 3.6s | 4.68 req/s |
| L1 | 30 | 1,202 | 0 | 95ms | 680ms | 4.2s | 13.47 req/s |
| L1 | 50 | 1,925 | 0 | 140ms | 890ms | 3.7s | 21.47 req/s |
| L3（30 分钟） | 10 | 6,717 | 0 | 73ms | 450ms | 1.1s | 3.73 req/s |

资源（5 分钟窗口）：API 8 进程 RSS 1,115→1,119MB（峰值 1,140），CPU 均 25.9%/峰 61.0%；worker 4 进程 17→16MB。

## 兼容性

| 浏览器 | 版本 | 页面 | 截图 |
| --- | --- | --- | --- |
| Chrome（Chrome for Testing） | 159.0.8154.59 | 5/5 正常 | 5 张 |
| Edge | 158.0.4370.61 | 5/5 正常 | 5 张 |
| Firefox | 159.0 | 5/5 正常 | 5 张 |

注：Chromium 系控制台出现 2 条 409（`PREDICTION_NOT_READY`，仓库尚未预测），属预期，非兼容性缺陷；判定依据与复现命令见 `compatibility/README.md`。

## 交付物

| 文件 | 状态 | 说明 |
| --- | --- | --- |
| `performance/性能测试报告.docx` | 完成 | 5 页 / 4 图 / 8 表，数据来自 L1、L3、D 与资源采样 |
| `compatibility/summary.json` + `screenshots/` | 完成 | 三浏览器 × 5 页面 = 15 张截图 |
| `security/report.docx` + `evidence/` | 完成 | 14 条安全用例，全部拦截 |
| `test_cases.xlsx` | 完成 | 117 条：**117 通过 / 0 失败 / 0 待执行**（ST-049/ST-050 为真实用户单样本走查）；异常 28 + 边界 14 = 35.9% |
| `bug_list.xlsx` | 完成 | **14 条缺陷全部「已关闭（已回归）」**，闭环率 100%；BUG-012/013/014 为系统测试新发现并已回归 |
| `prompts/*.docx` | 完成 | security / performance / compatibility / system_cases / usability 五份 |
| `usability/questionnaire_result.xlsx` | 完成 | T1 填写 12 量表题 + 3 开放题，总体均分 4.08 |
| `reports/test_plan.docx`、`reports/summary_report.docx` | 完成 | v1.0 正式稿：计划 10 章 5 页，总结 11 章 7 页 |
| `screenshots/ui/`、`usability/screenshots/` | 完成 | ST-051/052/053/054 界面回归截图；易用性主流程 00–08 截图与深色主题截图（真实用户 T1） |

## 待办

- [x] R1、R2、R3 完成并记录
- [x] D 并发接入（4 仓库）
- [x] L1 三档并发、L3 30 分钟稳定性与资源采样
- [x] B 训练计时、C 预测计时、E 阈值重算
- [x] 三浏览器兼容性
- [x] 汇总性能报告、用例表、缺陷清单、提示词归档
- [x] 界面回归走查 ST-051~054（截图在 screenshots/ui/）
- [x] 全量重跑并闭环 ST-086（阈值 0.9 后有缺陷数减少：0.7→7，0.9→1）
- [x] BUG-012/013/014 回归关闭，bug_list 14 条全部闭环
- [x] 易用性走查与问卷 ST-049/050（2026-12-18 真实用户走查 T1：完成率 100%、9.35 s、均分 4.08；单用户样本，结论供参考）
- [x] `reports/test_plan.docx`（10 章 5 页）、`reports/summary_report.docx`（11 章 7 页）定稿
- [x] AI-R3 抽样人工复核（2026-12-24，吴琦复核 24 条抽样，全部通过，已回填 test_cases.xlsx 复核状态；记录见 system_test/ai_r3_review.xlsx）
- [ ] R4 loguru 增量分析（未继续，D 场景已覆盖并发接入，本项不纳入结论）
