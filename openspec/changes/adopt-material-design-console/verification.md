# Material 3 视觉重构验收记录

日期：2026-11-06

## 环境

- 前端：Vite 开发服务器 `http://127.0.0.1:5173`
- 后端：FastAPI/Uvicorn `http://127.0.0.1:8000`
- 浏览器：Playwright Chrome for Testing
- 演示账号：`demo / demo-12345`
- 演示模式：URL `demo=1`，全站显示“演示数据”标识

## 自动化验证

| 项目 | 结果 |
|---|---|
| `npm run lint` | 通过 |
| `npm run test -- --run` | 47 个测试文件、348 个用例全部通过 |
| `npm run build` | 通过；CSS 约 121.2 kB，Instrument Sans 仅打包 latin 子集 |
| `openspec validate adopt-material-design-console --strict` | 通过 |

### 页面级横向溢出检查

使用 Playwright 遍历仓库管理、风险列表、提交详情、趋势、数据集、训练、模型管理、评估、预测、九宫格自检和调试台，在 1440 / 1024 / 768 三档视口检查 `document.documentElement.scrollWidth - window.innerWidth`：

- 33 个页面/视口组合全部为 0，没有页面级横向溢出。
- 模型清单的宽表仍保留表格内部横向滚动，避免压缩指标列或隐藏指标。

## 视觉走查

| 范围 | 结果 |
|---|---|
| 1440 桌面布局 | 导航展开态、浮动 drawer、tonal top app bar、页面标题与卡片层级一致 |
| 1024 窄桌面 | 风险概览改为两列、筛选区横向排布；详情页侧栏卡片下移；没有截断 |
| 768 移动布局 | 侧栏进入 modal drawer；风险概览两列、审查洞察单列；表格保留固定操作列并在表内横向滚动 |
| 导航收起 | 280px drawer 收起为 88px rail，图标、选中态、标题提示和运行状态仍可用 |
| 移动导航 | 打开、Esc 关闭、点击导航项关闭；抽屉内不再重复品牌头 |
| 浅色主题 | 冷白页面、纯白卡片、明亮皇家蓝主色、tonal KPI 与状态 Chip |
| 夜间主题 | 深海军蓝背景，卡片与页面有层级差异，文字、图表、表格和弹层可读 |
| 登录页 | 冷白背景、tonal 装饰面、圆角 24px 登录卡和 primary 按钮 |
| 演示模式 | 顶栏红色“演示数据”Chip、全局提示条和页面内标识一致 |
| 页面表面层级 | 页面使用更深的冷蓝底，普通卡片、KPI、指标卡和侧栏使用独立浅色表面，避免与背景混色 |
| 顶栏对齐 | 顶栏与演示条的左右外缘对齐内容区，而不是贴住 app 主列边缘 |
| 表格对齐 | 文本左对齐；概率、指标右对齐；状态、时间和操作居中；操作按钮不换行 |
| 风险工作台 | 参考 DeepJIT、JIT-Fine/JIT-Smart、JITLine 的提交级风险 + effort-aware + 行级定位流程，补齐审查概览、筛选、列表、本页构成与优先审查建议 |
| 顶栏返回 | 风险页返回仓库页；提交详情返回风险列表；根页面不显示返回 |

截图保存在本地 `output/playwright/`（已加入 `.gitignore`，不随代码提交）。关键截图包括：

- `m3-bright-repositories-1440-v2.png`
- `m3-bright-risk-1440-v2.png`
- `m3-bright-detail-1440-v2.png`
- `m3-bright-dashboard-1440.png`
- `m3-bright-models-1440.png`
- `m3-bright-evaluation-1440.png`
- `m3-bright-login-1440.png`
- `m3-bright-risk-1024.png`
- `m3-bright-risk-768.png`
- `m3-bright-nav-768-v2.png`
- `m3-bright-training-768.png`
- `m3-bright-dataset-768.png`
- `m3-bright-dashboard-dark-1440.png`
- `fix-dataset-aligned-1440.png`
- `fix-models-after-v2.png`
- `fix-repositories-after-v2.png`
- `fix-risk-card-after-v3.png`
- `topbar-hidden.png`
- `risk-redesign-final.png`
- `risk-redesign-768.png`
- `risk-redesign-dark.png`
- `input-radius-after.png`
- `workflow-dataset-1440-light.png`
- `workflow-dataset-768-light.png`
- `workflow-dataset-1440-dark.png`
- `workflow-dataset-600-dark.png`
- `workflow-training-1440-dark.png`
- `workflow-evaluation-model-1696.png`
- `workflow-models-1440-dark.png`
- `wide-dataset-1696-dark.png`
- `cobalt-clay-repositories-light.png`
- `cobalt-clay-repositories-dark.png`
- `cobalt-clay-dataset-light.png`
- `cobalt-clay-dashboard-light.png`
- `cobalt-clay-dataset-import-light.png`
- `cobalt-clay-evaluation-light.png`

## 字号与卡片密度

- 正文、表格与表单提升到 15px，辅助文字 13px，`--text-display` 提升到 34px；body 增加 `0.006em` 正字距，标题负字距收敛到 `-0.015em`。
- 数据集公开导入卡取消等高拉伸，改为两个可选数据集行 + 导入按钮；移除与卡片说明重复的正文，CSV 上传卡保留自身自然高度。
- 评估条件卡改为两列（模型 / 阈值）+ 指标整行，避免宽屏下三列被过度拉开。
- 风险洞察双卡改为顶部对齐，内容较少的卡片不再被拉伸出内部空白。
- SectionCard 头部收紧为 `18 / 24 / 12`，内容区为 `16 / 24 / 24`，并清零首尾元素外边距；模型清单、评估条件和导入卡的标题与内容节奏一致。
- 70 个页面/视口组合（480–2560）重新检查，仍无页面级横向溢出，顶栏与内容边界一致。

## 可访问性与动效

- 使用 Tab 键验证顶栏和导航按钮可获得焦点，焦点轮廓为 2px primary。
- `prefers-reduced-motion: reduce` 下页面进入动画为 `none`。
- 导航按钮保留 `aria-label` / `aria-expanded` / `aria-pressed`，状态不只用颜色表达。
- 风险、错误、警告和成功均使用“文字 + 图形 + 容器色”组合，不只依赖颜色。

## 顶栏滚动行为

- 页面位于顶部时顶栏保持可见，不播放隐藏动画。
- 向下滚动超过 24px 且继续向下时，顶栏添加 `is-hidden` 并向上平移出视口。
- 向上滚动超过 8px 或回到顶部时，顶栏恢复显示。
- 隐藏时同时设置 `aria-hidden="true"` 和 `inert`，顶部主题、演示模式与用户菜单不会进入 Tab 顺序。
- 焦点仍停留在顶栏内部时不会强制隐藏，避免可见控件突然失去焦点。
- Playwright 在 1440 视口验证：滚动到 900px 后 `transform=translateY(-88px)`、`opacity=0`、`inert=true`；向上滚动后恢复 `transform=none`、`opacity=1`。

## 风险审查工作台与返回

- 风险页统计明确区分“匹配提交（当前筛选）”与“当前页高风险 / 平均概率”，不把页面统计冒充全仓库统计。
- Effort-aware 指标读取当前生效模型的 Recall@20%LOC 与 Popt；模型未评估时显示「—」。
- 优先审查建议只使用当前页数据，按缺陷概率从高到低排序，可直接进入详情。
- 顶栏返回按页面层级执行：详情 → 风险、风险/数据集 → 仓库、训练/评估/模型/预测形成模型工作台链路。
- 手工验证：风险页点击顶栏返回后 URL 为 `?repo=7&demo=1`，页面回到仓库管理并保留仓库上下文。

## 同心圆角与输入框裁切

- 统一阶梯：外层卡片 24px、内层面板 16px、控件 12px、Chip 8px。
- Ant Design 表格容器改为 16px 内层圆角，避免与外层 24px 卡片冲突。
- `Input allowClear` 外层设为 42px、内层 input 撑满内容区并保持透明背景，输入图层不再生成独立圆角。
- Chromium / Edge 自动填充会以内部样式强制绘制方形蓝底；已用 `:-webkit-autofill` 内阴影覆盖为当前输入表面色，同时保留自动填充文字与光标颜色。
- Playwright 聚焦长仓库地址验证：只保留一层蓝色焦点边框，内层背景不再溢出；浅色与夜间模式均使用同一套表面角色。

## JIT 工作流连贯性

- 主导航按真实链路排序：数据准备（仓库、数据集）→ 模型构建（训练、评估、管理）→ 预测与审查（预测、风险）→ 质量复盘（趋势）→ 验收调试。
- 数据集、训练、模型管理、风险、趋势、演示评估与演示预测页底部统一使用 `WorkflowNext` 操作条，直接进入下一阶段。
- 数据集 → 训练保留当前仓库与特征集；训练 → 模型管理保留仓库；模型生效 → 风险、风险 → 趋势 → 风险形成闭环。
- 空数据集、空趋势、无仓库训练与预测未就绪状态均提供前置或补救入口，而不是只显示说明文字。
- 浏览器实测：数据集页「进入模型训练」进入 `?view=training&repo=7&demo=1`；训练完成后「比较全部模型」进入 `?view=models&repo=7&demo=1`。
- 视觉检查：1440 浅色、1440 夜间、768 与 600 窄屏均无横向溢出；600 窄屏下操作条改为单列全宽按钮。

## 跨页面模型选择

- `model` 已写入控制台 URL；模型评估、预测与模型管理共用同一选择，非法 id 或未选择时回落到生效模型。
- 评估页可从 8 个演示模型切换；模型名、AUC、F1、Precision、MCC、Recall@20%LOC、Popt 与阈值曲线随选择更新。
- 浏览器实测：评估页选择随机森林后 URL 变为 `?view=evaluation&repo=7&model=2&demo=1`；切换到预测页后模型下拉仍为「随机森林 · kamei14」。
- 模型管理页只管理「生效模型」，不展示共享分析模型选择；评估与预测页可以独立选择模型，避免两个“当前”概念混淆。
- 训练完成后设为生效会同步共享模型选择，评估/预测可以直接沿用。

## 宽窄屏审查

- 使用 Playwright 遍历 10 个业务页 × 7 档宽度（480 / 600 / 768 / 1024 / 1440 / 1920 / 2560），共 70 个页面/视口组合。
- 所有组合 `document.documentElement.scrollWidth - window.innerWidth` 均为 0，没有页面级横向溢出。
- 顶栏、演示提示条与 `.ui-page` 在 480–2560 下左右边界一致；2560 下三者均为 668–2196，主内容为 632–2232（含 36px gutter）。
- 主内容保持 1600px 最大宽度并在可用区域居中；2560 下左右留白对称。
- 数据集「按年正例率」从固定 660px 改为最大 1100px 并居中：1920/2560 下左右间距一致，不再贴左缩成一条窄图。
- 1024/768/600/480 下筛选、卡片、操作条自动重排；宽表保持自身容器内横向滚动，不撑宽页面根节点。
- 模型表固定操作列在行悬浮/选中时使用不透明白底，避免下方指标数字透过 sticky 操作列显示。

## Cobalt Clay 配色

- 浅色主题：钴蓝 `#2456a6`、陶土 `#a95336`、鼠尾草 `#5c7462`、暖纸色 `#f5f1ea`。
- 夜间主题：亮钴蓝 `#afc6ff`、浅陶土 `#ffb59f`、浅鼠尾草 `#b5ccb8`、石墨表面 `#121619`。
- 风险红、警告黄、成功绿分别使用 `#b3261e` / `#8a5a00` / `#1f6b45`，不与品牌三色合并。
- Ant Design token、ECharts fallback、表格 hover/fixed cell 与图表 tooltip 背景同步到新色系。
- 表面层级：页面暖纸色 → 侧栏/顶栏 `surface-container-low` → 卡片暖象牙白 `surface-container-lowest`，避免纯白卡片与米色背景硬切。
- 导航当前项使用实心钴蓝；演示模式改为警告黄 Chip；`PUBLIC GIT` 改为中性 Chip；高风险 KPI 改为暖白卡片 + 红色顶边/红字。
- 对比度实测：浅色主按钮 7.10、主容器 12.93、陶土按钮 5.28、鼠尾草按钮 5.09、正文 14.11；夜间主按钮 8.04、正文 15.96，均高于 WCAG AA 正文阈值。

## 已知边界

- 旧 `src/index.css` 仍作为 legacy layer 保留，迁移期用于未完全拆分的页面规则；没有删除历史样式，避免影响并行功能 PR。
- Ant Design 表格内部的必要覆盖仍使用少量 `!important`，页面层不再新增 `!important`。
- 模型管理宽表在 1440 下仍需表格内横向滚动；这是保留全部 6 个指标的取舍。
- 本 change 不修改任何后端、接口、训练、评估、预测或 SZZ 行为。
- PR #55 的功能重构与 CI 测试稳定性修复在独立分支处理，本 change 只负责视觉体系。
