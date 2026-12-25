# OpenSpec 目录索引

> 整理日期：2026-12-24。当前无进行中的 change；全部 67 个历史 change 已归档；21 个能力域主规格通过 `openspec validate --all`。

## 归档说明

- 主规格位于 `openspec/specs/`，是当前产品行为的唯一事实来源。
- 历史提案位于 `openspec/changes/archive/`，按归档日期分组，保留 proposal/specs/design/tasks 等原始产物。
- 2026-12-24 归档的 16 个新增历史变更采用 `--skip-specs`：其 delta 规格写于早期迭代，与后续主规格（二分类阈值、评估分离、按仓库特征集提取、账号与租户隔离等）不一致，无法直接合并；因此作为历史记录保留，不覆盖当前主规格。
- 部分历史任务的 tasks.md 仍有未勾选项，已按用户要求归档，未勾选项保留用于回溯。
- 说明：本次 21 个主规格中尚无独立命名的 `user-access` 与 `tenant-isolation` 能力域；相关行为已在代码和归档提案中实现，后续如需正式化可另立 change 补充主规格。

## 主规格（openspec/specs/，21 个）

- `specs/analysis-pipeline/spec.md` —— 把离线分析的各模块（解析、缺陷标注、专家与语义特征、样本组装、模型训练、预测）编排成一次可追踪、可重试的分析任务，使「接入仓库 → 产出风险预测」形成完整闭环。
- `specs/audit-and-quota/spec.md` —— 让多租户系统在「看得见」之外还能「查得到」：关键写操作留下不可篡改的审计记录，按账号边界记录操作者、动作、目标与时间，便于事后追溯与责任认定。
- `specs/bugfix/spec.md` —— 明确归因方法不受支持时的反馈，确保训练任务结束后释放并发名额。
- `specs/concurrency-safety/spec.md` —— 保障多用户并发操作下的状态一致：同一仓库训练互斥、任务状态流转安全，并避免并发请求互相覆盖或破坏已有数据。
- `specs/cross-repo-prediction/spec.md` —— 定义使用任一已训练模型预测其他仓库提交时的模型来源标注、特征集兼容性检查、跨仓库使用边界与不兼容时的降级行为，确保预测结果可追溯且不会误用模型。
- `specs/dataset-name-validation/spec.md` —— 完善上传输入校验：限制数据集上传名称与扩展名，拒绝伪装类型、非法字符与路径穿越，防止不安全文件进入系统。
- `specs/dataset-upload/spec.md` —— 定义用户上传两列 CSV 样本时的字段解析、提交哈希与标签校验、重复样本去重、质量结论统计和数据集登记行为，保证导入数据可追溯且质量可控。
- `specs/delivery-engineering/spec.md` —— 为项目提供规范与质量门禁、非功能需求的验证证据，以及可复现的容器化部署方式，保证交付过程可复现、可追溯、可审计。
- `specs/docker-deployment/spec.md` —— 提供可复现的容器化部署方式：通过 Docker Compose 一键启动数据库、后端、离线 worker 与前端，并支持健康检查与模块拆分。
- `specs/feature-engineering/spec.md` —— 为每次代码提交计算 Kamei 14 维代码变更度量元，把提交元数据变成可比较的数值特征，为缺陷预测模型提供输入。
- `specs/global-model/spec.md` —— 定义使用全部仓库已标注样本训练全局模型、在训练完成后选择并切换系统生效模型的行为，同时规定没有可用样本时的失败语义。
- `specs/missing-feature-cleaning/spec.md` —— 定义缺失特征样本的入库、清洗与预测跳过规则。
- `specs/model-scope-consistency/spec.md` —— 统一仓库、数据集与全局模型的适用范围，约定样本预览、训练、筛选、取消分析及清单预测行为。
- `specs/model-training/spec.md` —— 基于特征样本训练缺陷预测模型，输出缺陷概率，并用 effort-unaware 与 effort-aware 两类指标评估模型，登记当前生效模型以支撑在线预测服务。
- `specs/prediction-explanation/spec.md` —— 输出每次提交的缺陷概率与对应的风险等级，使代码评审员能够快速判断应当优先审查哪几条提交。
- `specs/repository-analysis/spec.md` —— 接收 Git 仓库分析任务，克隆并解析提交历史，提取提交元数据与变更统计，为下游特征工程提供带标签的样本来源。
- `specs/resource-cleanup/spec.md` —— 定义生效模型的维护方式、模型删除以及相关预测结果清理的生命周期约束，确保任一时刻只有一个生效模型且删除操作不会留下孤儿预测。
- `specs/risk-thresholds/spec.md` —— 规定二分类判定、按账号更新阈值、阈值持久化与存量预测重分级。
- `specs/scheduled-sync/spec.md` —— 定义 worker 定时巡检已分析仓库、比较远端 HEAD 与入库提交、发现新提交后重新排队增量分析的行为，并规定无变化、分析中与默认关闭场景。
- `specs/semantic-only-feature-set/spec.md` —— 允许单独选用代码语义特征，支持同一数据上与专家特征及融合方案进行对比。
- `specs/web-console/spec.md` —— 面向代码评审员提供风险提交列表、提交详情，通过 REST 接口读取后端数据，让评审员快速判断应当优先审查哪几条提交。

## 归档 change（openspec/changes/archive/，67 个）

### 2026-10-14（1 个）

- `changes/archive/2026-10-14-establish-jit-core-specs/` —— 项目已完成《产品需求文档》与《产品设计文档》，但 `openspec/specs/` 仍为空——系统「必须做什么」只存在于叙述性文档里，无法被 `openspec validate` 校验，也不能直接作为实现与测试的依据。

### 2026-10-15（2 个）

- `changes/archive/2026-10-15-add-kamei-features/` —— 模型无法直接吃提交元数据，必须先把每次提交转成可比较的数值特征。
- `changes/archive/2026-10-15-add-semantic-features/` —— Kamei 14 维只刻画了变更的规模、分散度与开发者经验，丢掉了代码本身的语义。

### 2026-10-19（3 个）

- `changes/archive/2026-10-19-add-repo-ingestion/` —— 评审员需要一个入口把待审的公开仓库交给系统，并在解析期间看到进度。
- `changes/archive/2026-10-19-add-szz-labeling/` —— 仓库接入阶段只解析了提交元数据，样本还没有标签——没有标签就无法组装样本集，也就无法训练任何有监督模型。
- `changes/archive/2026-10-19-recover-interrupted-analysis-tasks/` —— `add-repo-ingestion` 的 worker 在领取任务时会先把状态置为 `RUNNING` 并提交。

### 2026-10-23（3 个）

- `changes/archive/2026-10-23-add-baseline-prediction/` —— 有了 14 维特征之后，评审员真正要看到的是「哪几次提交风险高」。
- `changes/archive/2026-10-23-add-risk-console/` —— 后端产出风险概率后，评审员需要一个界面把「该先看哪几次提交」呈现出来。
- `changes/archive/2026-10-23-add-sample-export/` —— 课程要求样本集可导出，供复现实验与外部核对。

### 2026-10-30（7 个）

- `changes/archive/2026-10-30-add-commit-history-context/` —— 当前 LSTM 把提交的 782 个特征（14 维专家特征 + 768 维语义向量）当作 782 个时间步： 这些特征之间没有先后顺序，LSTM 学的是一条不存在的序列，既没有时序语义，又因为时间步 过长成为训练最慢的一环（占训练时间约 70%）。
- `changes/archive/2026-10-30-add-defect-dashboard/` —— 风险列表只能回答「这次提交危不危险」，回答不了「这个项目整体在变好还是变差」「哪个模块是重灾区」。
- `changes/archive/2026-10-30-add-model-suite/` —— MVP 阶段只有一个基线模型，无法回答「哪种模型更好」「加语义特征到底有没有用」这两个课程明确要求回答的问题。
- `changes/archive/2026-10-30-add-repository-detail/` —— 仓库管理页目前只能调用 API-02 拉取分页列表，再在前端按 id 过滤出目标仓库；详情页与状态轮询因此没有「单个仓库」的权威数据来源，刷新后还可能和列表口径不一致。
- `changes/archive/2026-10-30-add-risk-explanation/` —— 只给出「高风险」标签对评审员没有帮助——他还需要知道「为什么」。
- `changes/archive/2026-10-30-fix-deep-model-artifacts/` —— 管线日志显示「3 个模型的产物无法序列化（不参与生效选择）：cnn、lstm、transformer」。
- `changes/archive/2026-10-30-tune-training-throughput/` —— --train-only 全流程仍需约 8 分钟，且上一轮优化（Transformer token 782→39）**没有降低总耗时**： 省下的注意力时间被别处吃掉了。

### 2026-11-10（10 个）

- `changes/archive/2026-11-10-add-configurable-thresholds/` —— 图 3⑥ 要求风险阈值可配置。
- `changes/archive/2026-11-10-add-cross-repo-prediction/` —— 图 3⑤ 要求「选择待预测数据集进行预测」。
- `changes/archive/2026-11-10-add-dataset-upload/` —— 图 2 的「方案二：用户自己准备数据集」目前没有落地：数据集页只能导入内置公开数据集，用户手里已有的样本 CSV 无法进入系统，也就无法参与后续训练。
- `changes/archive/2026-11-10-add-evaluation-positives-guard/` —— 实测发现 flask（2000 提交）的测试集只有 **2 个正例**：SZZ 需要「未来的修复提交」才能 标记缺陷，而按时间切分的测试集正好落在最近的一批提交上，它们的修复还没发生，标签被 记成 False。
- `changes/archive/2026-11-10-add-global-model/` —— 图 3⑤ 要求「没训练时回退全局模型」。
- `changes/archive/2026-11-10-add-metric-filter/` —— 《本周分工》C2 要求「评价指标可勾选」：接口支持 `metrics=auc,mcc`，前端勾选后表格只显示勾选列。
- `changes/archive/2026-11-10-add-resource-cleanup/` —— 图 3① 要求「已训练模型、算法库可管理」，但当前系统只能新增、不能删除：模型管理页的删除按钮只能置灰并注明「需后端提供删除接口」，仓库接入页也没有移除入口。
- `changes/archive/2026-11-10-add-scheduled-sync/` —— 图 3⑨ 的多形态入口本期不做，但要求保留「新提交自动进入系统」的最小能力。
- `changes/archive/2026-11-10-adopt-material-design-console/` —— 当前工作台已经完成业务主链路重构，但视觉层仍同时受到旧 `index.css`（约 3300 行）与新令牌体系影响：页面字号、圆角、阴影和密度不统一，侧栏与顶栏更像通用后台，卡片和表格缺少清晰的表面层级。
- `changes/archive/2026-11-10-rebuild-web-console/` —— 当前前端是在课程迭代中逐页叠加出来的：页面从 5 个增长到 11 个，`index.css` 已接近 2800 行，设计令牌同时散落在 CSS 变量和 TypeScript 常量中，各页面各自定义卡片、筛选栏、空状态与错误提示，导致视觉层级不统一、业务上下文容易丢失，也让新接口和…

### 2026-11-19（7 个）

- `changes/archive/2026-11-19-add-dataset-model-training/` —— 当前「上传数据集」只提供 `commit_hash + 标签` 两列，训练时必须与本仓库已算好的特征取交集才能用。
- `changes/archive/2026-11-19-complete-preprocessing-pipeline/` —— 验收图（图 1「一个典型的机器学习系统是什么样的？
- `changes/archive/2026-11-19-fix-model-scope-consistency/` —— 风险列表、提交详情、趋势看板、模块分布与 CSV 导出各自用一套规则挑选「当前展示哪个模型」，结果互相矛盾： 1. 用 A 仓库模型预测 B 仓库后（跨仓库预测），B 仓库的风险列表与详情**看不到**这批预测——`backend/app/services/prediction.…
- `changes/archive/2026-11-19-fix-review-model-follows-prediction/` —— 用户在预测页选了某个模型、点「发起预测」并跑到 100% 之后，风险列表显示的仍是本仓库的生效模型， 和刚刚选择的模型对不上： - 预测页对 `repository 2` 用 `cnn-2-1` 生成 2670 条预测，风险列表徽标依旧显示 `xgboost-2-8`； - 原因…
- `changes/archive/2026-11-19-switch-to-binary-defect-threshold/` —— 老师给出的验收口径是「阈值 0.5：≥0.5 判为有缺陷，<0.5 判为无缺陷」。
- `changes/archive/2026-11-19-unify-model-console-and-repository-labels/` —— 仓库接口暴露的是可能断层、可能被复用的数据库主键（如 1、5、6、7、8），前端直接把它展示成 `#8`，既不稳定也容易让用户误以为是连续业务编号。
- `changes/archive/2026-11-19-wire-dataset-labels-into-training/` —— 工作台需要列出已登记的数据集（标识、名称、样本数、登记时间），用户才能在选择数据集时看到有哪些可选。

### 2026-12-15（1 个）

- `changes/archive/2026-12-15-add-unlabeled-repo-prediction/` —— 当前所有仓库接入后都会自动执行 SZZ 缺陷标注，系统缺少「只做特征提取、不做缺陷标注」的分析方式，导致不需要标签或标签质量不可靠的仓库无法只产出特征供已有模型预测。

### 2026-12-16（1 个）

- `changes/archive/2026-12-16-fix-training-evaluation-consistency/` —— `model-training` 规范已把「评估」拆成用户显式动作（训练只留存测试集打分，不写指标、不登记生效模型）。

### 2026-12-18（1 个）

- `changes/archive/2026-12-18-scope-feature-extraction-to-repository-sets/` —— 仓库接入时勾选的特征集目前只约束训练与展示端的可选范围，分析管线仍然无条件计算 Kamei 14 维特征，并在 worker 默认配置下额外计算语义向量；重试/同步仓库还会把已有 `feature_sets` 覆盖成默认的 `kamei14`。

### 2026-12-23（10 个）

- `changes/archive/2026-12-23-add-audit-and-quota/` —— 多租户隔离（P0）解决了「看不到别人的数据」，但仍留下运营层面的空白：出了问题查不到谁在什么时候改了什么；审计需要统一的落点，否则每个接口各自实现一套，行为会漂移。
- `changes/archive/2026-12-23-add-prediction-write-safety/` —— 预测的写路径现在是「先删本仓库旧预测、再写新预测」，中间没有任何互斥：两个请求同时跑， 后一个的删除会把前一个刚写的行扫掉，表现为「预测完条数不对」「列表忽多忽少」。
- `changes/archive/2026-12-23-add-soft-delete-and-retention/` —— 多租户与并发三件事做完后，P3 还剩两个尾巴：删除模型是**硬删除**，产物的清理和数据库写入绑在一起，删失败就两边不一致；预测行虽然每次都按提交删旧模型，但仓库里历史模型的预测仍是线性增长，占空间又不被读取。
- `changes/archive/2026-12-23-add-training-job-queue/` —— 训练目前跑在 API 进程的 daemon 线程里：进程一重启任务就丢，多账号同时点「开始训练」会 一起抢 CPU，而且没有全局视角的并发上限——一个人连点两下就能把机器占满。
- `changes/archive/2026-12-23-add-worker-lease-concurrency/` —— 离线 worker 目前假设「只有一个进程」：`_claim` 先 `SELECT` 再 `UPDATE`，两个 worker 同时挑中同一任务会双双执行；进程崩溃后 `RUNNING` 任务只能靠「启动时全表复位」清理， 多 worker 部署时会互相抢走对方正在跑的任务。
- `changes/archive/2026-12-23-harden-concurrency-safety/` —— Sprint 3 集成测试在真实并发下暴露了两个问题： 1. 5 个并发训练请求同时通过「已有运行批次」检查，各自创建一个批次（全部 200）， 违背「同仓库同时只有一个训练批次」的业务约束； 2. 10 个并发预测请求在 SQLite 下同时 upsert 预测，部分请求返回…
- `changes/archive/2026-12-23-harden-docker-deployment/` —— 当前 `docker compose up` 能起四个服务，但离「交给别人一键部署」还差三件事： 1. **模型产物不共享**：backend 在线训练把 `.pkl` 写进容器内 `/data/models`，没有挂卷，容器重建即丢； worker 的离线管线也从同一路径读模型…
- `changes/archive/2026-12-23-harden-upload-validation/` —— 安全测试（SEC-003 / SEC-004）发现两处输入校验缺口： - 把合法 CSV 命名为 `evil.exe`、Content-Type 设为 `application/octet-stream`，上传仍被接收（201）； - 数据集名称 `' OR '1'='1` 被原…
- `changes/archive/2026-12-23-remove-model-quota/` —— 多租户配额体系中曾对每个账号的模型记录数设置 200 条上限，并在发起训练前检查。
- `changes/archive/2026-12-23-remove-resource-quotas/` —— 模型数量配额已经移除，账号级配额体系目前只剩仓库 20 个、数据集 20 个两项上限。

### 2026-12-24（21 个）

- `changes/archive/2026-12-24-add-auth-and-console-shell/` —— 《项目要求》随课程发的三张参考图里，第 1 张的九宫格第一格是「数据库存储」，其注释明确要求存「**用户信息**」并且「**关掉重开能恢复用户设置**」。
- `changes/archive/2026-12-24-add-dataset-console/` —— 《项目要求》附图 1 九宫格的第 ②③ 格分别是「缺陷数据收集（指定仓库、展示收集好的数据集、存进数据库、可导出）」与「数据清洗与预处理（删重复、处理缺失、删不一致、归一化，并能看每步前后变化）」。
- `changes/archive/2026-12-24-add-debug-console/` —— 答辩前需要一个**临时**界面回答两个问题： 1. 深层语义特征（CodeBERT 768 维）是否真的进入了模型，加入后指标有没有变化； 2. 8 个候选模型各自的训练指标是多少、哪个被登记为生效模型。
- `changes/archive/2026-12-24-add-defect-localization/` —— 现有系统只给出**提交级**的风险等级：评审员看到「这个提交危险」，但仍需逐行自查才能找到问题代码。
- `changes/archive/2026-12-24-add-fix-suggestion/` —— 现有系统的风险归因只回答「**为什么**这个提交危险」（`top_factors` + 自然语言说明），不回答「**该怎么改**」。
- `changes/archive/2026-12-24-add-incremental-and-comparison/` —— 代码在演化，缺陷模式也在漂移，一次训练出的模型会迅速过时；同时，本项目最核心的实验结论是「加入代码语义特征是否真的提升预测效果」。
- `changes/archive/2026-12-24-add-llm-fix-suggestion/` —— 现有修复建议由 `app/services/fix_suggestions.py` 的映射表直接取值，形式上「一条特征 → 一句话」， 多条建议的句式高度雷同，评审员读完仍不知道**这次改动具体该改哪**。
- `changes/archive/2026-12-24-add-model-management/` —— 《项目要求》附图 1 九宫格第 ① 格「数据库存储」明确要求存「**已训练模型**」与「**算法库**」，第 ④ 格要求「**多算法对比**」。
- `changes/archive/2026-12-24-add-semantic-only-feature-set/` —— 教师验收要求训练页提供三档特征集：**仅 Kamei 14 维**、**仅代码语义**、**两者组合**。
- `changes/archive/2026-12-24-add-tenant-isolation/` —— 当前系统是「单租户 + 单进程」假设：账号只是登录门槛，`repository` / `dataset` / `model_run` 都没有归属字段，任何登录用户都能读写全部数据；多副本部署或第二个账号接入时，会出现「看到别人的仓库」「改掉别人的阈值」这类问题，且无法回退。
- `changes/archive/2026-12-24-add-training-console/` —— 《项目要求》附图 1 九宫格第 ④ 格「模型训练」要求「切分训练/测试集、比例可调、选算法、设超参数、多算法对比」。
- `changes/archive/2026-12-24-add-xai-method-switch/` —— 《项目要求》图 3⑦「预测结果解释」要求「**选择不同 XAI 技术**，展示解释结果」，而现状有三个问题： 1. 归因结果**实际为空**：详情页读出 0 条风险因素，`_ensure_attribution` 用 `except Exception: return` 把真实原…
- `changes/archive/2026-12-24-align-backend-with-sprint3-console/` —— Sprint 3 前端（PR #88）已经按「数据集模型」这一作用域展示预测与风险数据，并把公开数据集样本 预览、全局训练的多仓库来源与超参做进了界面；后端有几处没有同步，导致： 1. 用公开数据集训练的模型在预测/风险列表/趋势里被标成 `global`（前端显示「全局模型」）…
- `changes/archive/2026-12-24-fix-attribution-training-quota/` —— Sprint 3 集成测试（韦东川）发现两个后端缺陷： - **#101**：LSTM / CNN / Transformer 预测后查看提交详情，SHAP 归因每次抛 `AttributeError: 'NoneType' object has no attribute 'di…
- `changes/archive/2026-12-24-fix-polling-termination/` —— 集成测试（《韦东川-集成测试》BUG-03）发现：仓库管理页的进度轮询只有 「列表中没有 QUEUED / RUNNING 的仓库」这一个终止条件。
- `changes/archive/2026-12-24-harden-delivery-and-performance/` —— 功能齐备之后，剩下的是「能不能一键跑起来」和「够不够快、好不好用」这两类问题。
- `changes/archive/2026-12-24-recompute-metrics-by-threshold/` —— 《项目要求》图 3⑥ 要求风险评估指标能随「用户设置的风险阈值」变化，而现状是： 1. 训练时用**固定 0.5** 阈值计算 F1 / Precision，结果直接写进 `model_run`； 2. A3 已经支持按仓库配置 `threshold_high` / `thres…
- `changes/archive/2026-12-24-reduce-transformer-tokens/` —— Transformer 把 782 个特征（14 专家 + 768 语义）逐个当作 token，自注意力复杂度是 O(782²)。
- `changes/archive/2026-12-24-speed-up-semantic-encoding/` —— 首次分析 2000 个提交时，语义编码约占 6~8 分钟（单条 ~0.2s），是数据链路里最慢的一段。
- `changes/archive/2026-12-24-support-missing-feature-cleaning/` —— 数据清洗有三步：去重、处理缺失特征、处理不一致标注。
- `changes/archive/2026-12-24-tune-deep-model-stability/` —— 《项目要求》图 3④「模型训练」要求 8 个模型的评估指标都在合理区间，而现状是： 1. **隐层宽度不一致**：只有 DNN 用 64，LSTM / CNN / Transformer 仍沿用 16。

## 活动 change（openspec/changes/）

- 无。

## 常用命令

```bash
openspec list --json        # 查看活动 change（当前为空）
openspec validate --all     # 校验主规格与归档后的 openspec 结构
openspec show <change>      # 查看某个历史 change
```
