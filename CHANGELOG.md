# 更新日志

本项目遵循[语义化版本](https://semver.org/lang/zh-CN/)，并在**每个 Sprint 结束时打 tag**，
作为「每个 Sprint 交付可演示、可运行增量」的验收证据。

## 版本与 tag 规范

| tag | 含义 | 对应阶段 |
|-----|------|---------|
| `v0.0.1` | 工程基线（仓库 + OpenSpec + 治理） | Sprint 0 启动 |
| `sprint-0` | Sprint 0 交付（工程基线 + 数据层 + 需求与设计定稿） | 第 1-3 周 |
| `v0.1.0` | MVP 首个可用版本 | Sprint 1（第 4-6 周） |
| `v0.2.0` | 核心功能与集成完成 | Sprint 2（第 7-9 周） |
| `v1.0.0` | 可发布版本 | Sprint 3（第 10-14 周） |
| `v1.0.0-final` | 验收答辩版本 | Final Release（第 15-16 周） |

打 tag 的约定：

1. `openspec validate --all --strict` 必须通过；
2. `openspec/specs/` 必须与产品实际行为一致；
3. 本次 tag 周期内归档的 OpenSpec change 需在 Release 说明中列出；
4. Release Notes 由 GitHub 依据 `.github/release.yml` 按 PR 标签自动分类生成。

## [Unreleased]

### 变更

- **仓库移除（`remove-repository` 任务 7.16 / 7.17 / 8.12）**：新增
  `DELETE /api/v1/repositories/{id}`，删除仓库及其提交、特征、预测，并清理本地克隆目录。
  仓库管理页的「移除」按钮从**硬编码 `disabled` 的占位**改为可用（该按钮此前只是对齐
  Figma 稿留下的占位，一直没有实现），点击弹二次确认，明示仓库地址与将删除的数据规模；
  成功后提示「已移除 N 条提交、M 条预测」，而不是只说「删除成功」。
  - **级联删除由应用层显式完成**：SQLite 默认 `PRAGMA foreign_keys=0`，模型上的
    `ondelete="CASCADE"` 在本地与测试环境不触发，只靠数据库会留下孤儿记录。
  - 分析中（`RUNNING`）的仓库拒绝删除并返回 `REPO_ALREADY_ANALYZING`：worker 此刻
    正在写这些表，删掉会让它写向已消失的行。前端也对该状态禁用按钮。
  - 删除当前选中仓库后清空选中状态，避免后续页面指向一个已不存在的仓库。

- **按模块的风险分布（`add-defect-dashboard` 任务 8.7）**：趋势概览新增「按模块的风险分布」
  卡片，消费 API-07 `GET /repositories/{id}/risk-distribution`。横向条形图，**条长表示提交数、
  颜色表示高风险占比**（≥50% 红 / ≥20% 橙 / 其余绿，按团队既有风险色体例跳档取值），
  条尾标注「N 条 · 占比」。模块数多时图表高度自适应（200~520px）。
  空态区分三种情形：无生效模型、无模块数据（旧仓库需重新分析回填 `commit.modules`）、
  加载失败。图表容器逻辑抽为 `components/charts/useAutoResize.ts` 供趋势图复用。
- **风险清单导出前端（`add-defect-dashboard` 任务 8.6）**：风险列表页新增「导出 CSV」按钮，
  对接已合并的后端导出接口；筛选参数与列表同源，成功提示「已导出 N 条」，
  `PREDICTION_NOT_READY` 单独给出可操作提示。新增 `apiDownload`（成功是文件流、
  失败仍是 JSON 信封，先看 content-type 再分流）与 `utils/download.ts`。
- **分析进度可视化（`add-defect-dashboard` 任务 7.15 / 8.11）**：`repository` 表新增
  `stage` / `progress_done` / `progress_total` / `progress_updated_at` 四列（迁移
  `0005_repository_progress`）。worker 按「每 100 条 或 每 1 秒」节流写回，使解析途中的
  真实进度能被 API 进程读到（原实现攒到循环结束才提交，途中另一个连接看不到任何数据）。
  API-02 相应返回阶段、已完成数、总量、百分比与心跳。仓库列表的「分析状态」列改为真实
  进度条：总量已知显示确定百分比，克隆阶段退回不确定条纹，心跳超过 90 秒未更新提示
  「可能已停止」——只有百分比没有心跳，用户无法区分「慢」与「死」。
- **修正接口时间字段缺时区标记（影响所有页面）**：`_iso()` 直接 `isoformat()` 输出无
  偏移量的朴素时间，而库里存的是 UTC；浏览器 `Date.parse` 会按本地时区解释，东八区
  凭空偏移 8 小时。表现为进度心跳「2 秒前」被显示成「8 小时无进展」、误报「可能已停止」。
  统一提取为 `app/api/v1/serializers.iso_utc`，对朴素时间补 `+00:00`。
- **趋势看板支持周 / 月粒度（`add-defect-dashboard` 任务 7.5 / 8.4）**：API-05 新增
  `granularity=week|month` 与 ISO 周分桶，响应保持 `months` 兼容；高风险统计统一只认
  当前生效模型。
- **前端工作台视觉与交互重构**：浅色纯色侧栏、可收起导航、浅色 / 深色主题持久化、
  查询参数支持浏览器前进后退；统一指标卡、表格、空状态和详情页风险诊断布局。
- **提交详情补充自然语言解释**：SHAP 贡献图下方直接展示每个风险因素的可读说明；
  详情页同时兼容后续 API 返回的作者、提交时间与改动规模元数据。
- **前端：实现风险提交列表页（`add-risk-console` 任务 8.2）**：默认按缺陷概率降序展示提交哈希、作者、提交时间、缺陷概率与风险等级，并显示当前生效模型标识；支持按风险等级筛选、按概率或时间排序、分页。空状态按「尚无预测结果 / 筛选无匹配 / 分页越界」区分提示，`PREDICTION_NOT_READY` 单独给出带错误码的说明。
- **前端：实现提交详情页（`add-risk-console` 任务 8.3）**：展示提交哈希、缺陷概率、风险等级，Kamei 14 维特征明细，以及风险因素贡献图与自然语言说明；区分正负贡献方向，`COMMIT_NOT_FOUND` 单独提示。
- **前端：实现仓库管理页（`add-risk-console` 任务 8.1）**：提供仓库接入表单（地址 + 提交数上限，前后端同口径校验）与仓库列表；存在未完成仓库时每 2 秒轮询进度，全部进入终态后自动停止。
- **前端单测补齐至 148 个**（覆盖核心组件与数据转换，任务 8.5）：含 14 维特征的条目数与顺序与后端一致性校验、贡献度归一化的边界与异常输入、进度轮询的启动/停止条件。
- **修正开发代理目标**：`frontend/vite.config.ts` 的代理目标由 `localhost` 改为 `127.0.0.1` —— Node 会把 `localhost` 优先解析为 IPv6，而 uvicorn 默认绑定 IPv4，用 `localhost` 会导致代理失败。

- 依据《项目要求》（2026/10/12 更新）与两份文档 v0.3，范围扩展四项：公开缺陷数据集接入、缺陷类型标注、代码深层语义特征提取、样本集与风险清单导出。
- 数据库由 5 张表扩展为 6 张（新增 `dataset`）；`commit` 增 `defect_type`，`feature_vector` 增 `feature_set` 与 `semantic_vector`；REST 接口由 6 个扩展为 8 个。
- 语义特征与 Kamei 14 维拼接后建模，形成「仅专家特征」与「专家 + 语义」两类特征集的对照实验；新增 `transformers` 依赖。
- **重构 OpenSpec change 结构（按交付切片）**：原单一基线 change 拆为 **13 个 change**。`establish-jit-core-specs` 收敛为 Sprint 0 交付基线（工程脚手架 + 数据层 + `delivery-engineering` 规格），其余 5 个能力域的规格改由「首次实现它的 change」携带 delta 引入，归档后逐块并入 `openspec/specs/`。
- **按需求文档的 MVP 口径校正 Sprint 1 边界**：S1 只交付「在线链路」——仓库接入、解析、Kamei 14 维、离线预训练模型推理、风险列表与风险因素展示；SZZ 缺陷标注、样本组装与切分、模型训练移至 Sprint 2。
- 重新界定 NF-1 性能口径：语义特征提取不计入 10 分钟时限，单独计时。
- 错误码表扩充至 15 条（新增 API-07/08 使用的 5 个错误码），并同步到 `backend/app/core/errors.py`。
- **移除《用户故事与验收标准》文档**：验收标准统一以 OpenSpec 规格中的 `#### Scenario` 为唯一来源，避免多处维护口径不一致。
- **《项目要求》四项可选附加功能全部纳入本期范围**：公开缺陷数据集导入（`add-szz-labeling` 3.9）、代码语义特征提取（`add-semantic-features`，已归档）此前已纳入；本次新增两项并立 change——行级缺陷可视化定位（`add-defect-localization`，U21）与缺陷修复建议（`add-fix-suggestion`，U22），用户故事由 20 条增至 22 条。
- **修订 `add-risk-explanation` 的既有决策**：其 design 原写「不做缺陷自动修复建议的生成」，与上述 U22 的范围扩展冲突，改为「修复建议由 `add-fix-suggestion` 单独引入，不属本变更范围」，消除规格与范围的不一致。
- **对齐前端技术栈表述**：`README.md` 与《产品设计文档》原写「React + TypeScript + Vite + ECharts / Ant Design」，但 `frontend/package.json` 仅安装 react / react-dom；表述改为「ECharts / Ant Design 计划于 Sprint 2 引入」，使文档与仓库实际一致。
- **`docs/` 交付文档同步至飞书主本 v0.4**：两份 docx 由飞书导出覆盖（需求文档补「可选附加功能的取舍」小节与功能说明 22 项；设计文档接口清单 6→9 个、补模块划分与页面接口对应关系、修订前端技术栈表述），并同步更新 `docs/README.md` 的版本与内容说明（原写「功能说明 20 项」「8 个 REST 接口」已过时；「用户调研结论」与需求范围明细表已补齐，从待办中移除）。

- **Sprint 0 收尾**：将 F14 由 `SCTR` 更名为 `NUC`（迁移 `0003`）；补齐 SQLAlchemy 仓储层（`backend/app/repositories/`）；归档 `establish-jit-core-specs`，`openspec/specs/delivery-engineering/` 首次生效。
- **Sprint 1 首项**：实现离线分析层 `backend/app/offline/`（Kamei 14 维特征计算 + 幂等落库），新增 20 个单测；归档 `add-kamei-features`，`openspec/specs/feature-engineering/` 生效。

### 计划中

- Sprint 0 收尾：打 `sprint-0` tag
- Sprint 1：实现 `add-repo-ingestion`、`add-kamei-features`、`add-baseline-prediction`、`add-risk-explanation`、`add-risk-console`

## [v0.0.1] - 2026-09-17

工程基线：仓库初始化、OpenSpec 规范驱动开发工作流、文档模板与仓库治理。

### 新增

- 仓库与工程基线：`README.md`、`AGENTS.md`、`.gitignore`、`.gitattributes`
- 引入 OpenSpec（规范驱动开发，SDD）工作流：`openspec/config.yaml`、`openspec/specs/`、`openspec/changes/`
- OpenCode 斜杠命令与技能：`.opencode/commands/opsx-*`、`.opencode/skills/openspec-*`
- 文档模板：`docs/产品需求文档.docx`、`docs/产品设计文档.docx`、`docs/用户故事与验收标准.docx`
- 仓库治理：PR 模板、Issue 模板（缺陷 / 需求）、标签体系、CODEOWNERS、CI 门禁、Release Notes 配置
- 团队信息与角色登记（组长：吴琦）
