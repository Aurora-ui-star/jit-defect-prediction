# Design

## Context

现有前端已经使用 React、Ant Design 与 ECharts，业务页面和交互链路完整。视觉层的主要约束来自历史实现：旧 `index.css` 仍包含约 3300 行页面选择器，与新 `styles/` 令牌并存；Ant Design 组件 token、CSS 变量和页面硬编码值三套来源互相覆盖。设计目标是在不改变接口、状态和页面行为的前提下，替换视觉规则的权威来源。需求见 `specs/web-console/spec.md`，动机见 `proposal.md`。

## Goals / Non-Goals

**Goals:**

- 建立可映射到 Ant Design 的 Material 3 语义令牌，覆盖浅色与夜间模式。
- 通过 cascade layers 隔离旧样式，使新视觉层无需依赖 `!important` 和高特异性覆盖。
- 统一导航、顶栏、页面骨架、卡片、表格、筛选、状态、按钮和图表。
- 保持现有路由、URL 状态、演示模式、偏好持久化和业务接口调用不变。

**Non-Goals:**

- 不引入 MUI、Material React 组件库或新的状态管理/路由框架。
- 不追求逐像素复刻 Google 产品，只采用 Material 3 的角色色、形状、层级和动效原则。
- 不修改任何业务文案所表达的能力边界，也不把演示数据改为真实结果。
- 不重写 ECharts 图表结构，只统一主题、字体、颜色和容器节奏。

## Decisions

### D1：保留 Ant Design，令牌映射到 Ant Design component tokens

**选择**：以 Ant Design 承载 Button、Input、Select、Table、Modal、Drawer 等交互组件；在 `ConfigProvider` 中把 Material 角色色和形状映射为全局与组件 token。

**理由**：现有测试、可访问性和业务交互都建立在 Ant Design 上，引入 MUI 会形成两套组件语义和更高的迁移成本。Material 3-inspired 的关键是视觉规则，而不是组件库名字。

**备选（未采用）**：全量替换为 MUI。理由：需要重写全部表单、表格和弹层，无法在本次验收周期内保证业务回归。

### D2：以角色色而非“蓝色主题”组织调色板

**选择**：采用 JIT Indigo 作为 primary，teal 作为 secondary，红/琥珀/绿分别承担错误、警告、成功语义。浅色默认 surface 为带轻微冷紫的 `#FBF8FD`，卡片使用 `surface-container-lowest`；夜间模式使用 `#121318` 系列 surface-container。风险语义继续使用高/中/低三级，但改为 Material tonal container 组合。

**理由**：Material 3 的可读性来自“角色 + 容器 + on-color”的成对关系。只替换一个主色会造成标签、卡片和图表色相互不协调。

**备选（未采用）**：沿用当前单色蓝加灰色边框。理由：无法形成清晰的 primary/secondary/error 层级，也是当前“东拼西凑”观感的主要来源。

### D3：用 CSS Cascade Layers 隔离旧样式，新样式保持未分层权威

**选择**：把旧 `src/index.css` 通过 `@import "../index.css" layer(legacy)` 加载到最低优先级层；新的令牌、基础、布局、组件、页面和兼容样式保持未分层，并按固定顺序加载。这样新样式既能覆盖 legacy 历史规则，也能覆盖 Ant Design 运行时注入的未分层结构样式，不再新增 `!important`。

**理由**：旧样式体量大且页面耦合深，直接删除会造成不可控回归；继续追加高特异性覆盖会让样式债务继续增长。若把新样式也放进 layer，Ant Design CSS-in-JS 的未分层规则会反向压过页面规则，导致 sticky、卡片布局等结构覆盖失效。因此只隔离 legacy，新层保持未分层。

**代价**：需要现代浏览器支持 cascade layers；项目目标浏览器已满足。旧样式在迁移期仍会保留部分未覆盖属性，需通过 `consistency.css` 逐页收敛。

### D4：排版采用 Instrument Sans + Noto Sans SC 回落

**选择**：拉丁字母与数字使用自托管 Instrument Sans Variable，中文优先使用 Noto Sans SC，再回落微软雅黑 UI、苹方。正文 14/22，页面标题 32/40，区块标题 18/26，辅助文字 12/16；表格与筛选统一 13–14px，不再使用 9–11px 的多套字号。

**理由**：Instrument Sans 的几何无衬线气质更接近 Anthropic 的产品排版，同时可自托管、离线可用；Noto Sans SC 保证中文字形完整。收敛字号能直接解决当前“字体不统一、信息发虚”的问题。

**备选（未采用）**：Roboto / Inter。理由：两者都偏通用后台观感，无法解决用户提出的“字体不够漂亮、缺少产品气质”的问题。

### D5：形状、elevation 与动效使用固定阶梯

**选择**：形状使用 4 / 8 / 12 / 16 / 24 / full 六档；卡片 20–24px、输入 12px、按钮 full、Chip 8px。默认通过 tonal surface 与 outline 表达层级，仅弹层和悬浮卡片使用 level 1–2 elevation。动效时长 150–250ms，缓动 `cubic-bezier(0.2, 0, 0, 1)`，并在 `prefers-reduced-motion` 下关闭非必要动画。

**理由**：Material 3 的层级主要靠表面色而非重阴影；固定阶梯可避免每个页面自选圆角和阴影。

### D6：导航采用 drawer / rail 双形态

**选择**：桌面展开态为 280px navigation drawer，收起态为 88px navigation rail；移动端使用模态 drawer。导航项使用 48px 高、full 圆角的活动指示器，图标与标签保持可读。顶栏为 64px tonal top app bar，保留面包屑、仓库上下文、演示模式、主题和用户入口。

**理由**：这是 Material 3 最稳定、最易识别的应用外壳形态，也直接满足“可收起”和“窄屏不挤占内容”的既有要求。

### D7：公共组件只改视觉契约，不改业务 API

**选择**：`PageFrame`、`SectionCard`、`DataState`、`FilterBar` 等组件保持现有 props 与可访问文本；通过样式层统一页头、卡片、筛选和状态。风险 Chip、概率条、表格和图表只替换视觉变量。

**理由**：现有 338 个前端测试依赖角色、文本和交互契约；视觉重构不应通过改组件 API 引入业务回归。

### D8：图表从 CSS 角色色读取主题

**选择**：ECharts 继续通过运行时读取 CSS 变量的 `chartTheme` 获取颜色，扩展 `surfaceContainer`、`outline` 与字体字段；趋势、模块分布和归因图共用同一组角色色。

**理由**：避免 TypeScript 与 CSS 两套色值漂移，并确保夜间模式切换时图表同步更新。

### D9：顶栏按滚动方向自动收起

**选择**：页面顶部 24px 内始终显示顶栏；向下滚动时给顶栏加 `is-hidden` 并平移出视口，向上滚动或回到顶部时恢复。隐藏时同时设置 `inert` 和 `aria-hidden`，避免键盘焦点落入不可见控件。

**理由**：固定顶栏在长列表和详情页会持续占用垂直空间；按方向收起既保留 Material app bar 的上下文，又减少遮挡。`inert` 解决仅用 CSS 隐藏时仍可 Tab 到隐藏按钮的问题。

### D10：顶栏返回按页面层级而不是浏览器历史

**选择**：用显式页面层级映射（详情 → 风险、风险/数据集 → 仓库、模型评估/训练/模型/预测形成模型工作台链路）驱动顶栏返回按钮；根页面不显示返回。

**理由**：浏览器历史会把用户带回外部页面或跳过中间页面，且无法保证风险筛选上下文。显式层级与导航分组一致，同时复用 URL 状态保留仓库、筛选和分页。

### D11：风险页按 JIT 审查工作流重组

**选择**：参考 DeepJIT、JIT-Fine/JIT-Smart 与 JITLine 共同的提交级风险、effort-aware 评估和行级定位工作流，把风险页重组为四段：审查指标 → 筛选 → 提交列表 → 本页构成与优先审查建议。

**理由**：现有两栏“筛选 + 单行表格”在大屏留下大量空白，也没有解释模型审查成本。新结构直接回答“有多少提交、本页多危险、模型审查效率如何、下一条该看什么”。所有统计明确标注“当前页”，避免把页面局部统计误读为全仓库统计。

### D12：同心圆角阶梯与安全裁切

**选择**：外层卡片 24px、内层面板 16px、表单控件 12px、Chip 8px；圆角容器统一裁切内部方形背景。`Input allowClear` 的内层 input 高度改为占满内容区并透明背景，避免与外层 wrapper 形成双层圆角。

**理由**：当前混用了 12/16/20/24 的卡片和子面板圆角，且 Ant Design 内部 input 被全局高度撑出 wrapper，导致焦点背景、边框和原生自动填充层溢出。固定阶梯和裁切规则能同时解决“圆角看起来随机”和“圆角溢出”。

## Risks / Trade-offs

- **旧页面选择器未被新层完全覆盖，出现半新半旧** → 用兼容层集中覆盖遗留页面类，完成 1440/1024/768 三档走查后再删减旧规则。
- **Cascade layers 改变既有覆盖顺序，可能让某些页面失去原样式** → 先保留 legacy 层，逐页截图对比；出现回归时只在新层补语义规则，不回退到 `!important`。
- **Instrument Sans 与中文回落的字重/行高不一致** → 中文优先使用 Noto Sans SC 并统一行高，表格数字使用 tabular-nums；在 Windows 与 Chromium 实际走查。
- **圆角和 tonal surface 过多会让界面显得松散** → 只用 6 档形状，卡片间距与内容密度同步收紧；窄屏降低大圆角。
- **Ant Design 组件内部样式不接受所有 token** → 仅对必要的结构类做低特异性覆盖，优先通过 ConfigProvider 解决。
- **视觉改造与功能 PR 并行导致冲突** → 视觉 change 基于 `feature/rebuild-web-console`，PR 指向 `dev`；功能 PR 合并后再同步基线。

## Migration Plan

1. 建立 M3 令牌、字体和 Ant Design 主题映射。
2. 调整样式入口为 cascade layers，验证旧页面仍可渲染。
3. 重构工作台外壳、导航、顶栏、页面骨架和公共组件。
4. 迁移表格、筛选、状态、风险 Chip、图表与登录页。
5. 用兼容层收敛遗留页面类，完成浅色/夜间与三档视口走查。
6. 运行 lint、测试、生产构建与 OpenSpec 校验，提交视觉 PR。

回滚策略：视觉改造独立于功能 PR；若出现大面积回归，可整体回退视觉分支，不影响已合并的业务主链路。
