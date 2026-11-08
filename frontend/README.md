# 前端结构说明

本文面向后续接手 `frontend/` 的同学，说明页面、样式、状态与接口层的位置，以及新增页面时必须遵守的约定。

## 技术栈与命令

- React 19 + TypeScript + Vite
- Ant Design 5（表单、表格、弹层）
- ECharts 5（趋势图；其他小图优先 SVG/CSS）
- Vitest + Testing Library

```bash
npm install
npm run dev
npm run lint
npm run test -- --run
npm run build
```

开发时 `/api` 由 Vite 代理到 `http://127.0.0.1:8000`。

## 目录

```text
src/
  api/           REST 客户端与接口类型
  components/    公共组件、图表、页面级组合组件
  components/console/
                 PageFrame / SectionCard / FilterBar / DataState 等页面骨架
  hooks/         异步资源与变更操作 Hook
  pages/         业务页面
  state/         URL 控制台状态、仓库缓存、用户偏好
  styles/        设计令牌、基础样式、布局、公共组件、页面层样式
  theme/         ECharts/SVG 需要具体色值时使用的令牌投影
  utils/         纯函数与格式化
```

## 视觉与样式

当前视觉体系采用 **Material 3-inspired Ant Design**：保留 Ant Design 的交互与可访问性，用 Material 3 的角色色、tonal surface、形状阶梯和排版层级组织界面。

`src/styles/tokens.css` 是视觉令牌的权威来源：

- 角色色使用 primary / on-primary / primary-container / surface / surface-variant / outline / error / warning / success 成对定义。
- 当前主题为 **Cobalt Clay**：钴蓝主色、陶土辅助色、鼠尾草第三色、暖纸/暖象牙表面；演示模式使用警告黄，风险红保持独立语义。
- 品牌色、表面色、文字色、边框、风险语义色、圆角、间距、elevation 与字体都从这里读取。
- 页面与公共组件只消费 `var(--...)`，不要新增硬编码色值。
- `src/theme/tokens.ts` 只是 ECharts 与内联 SVG 的 TypeScript 投影；改色时先改 CSS，再同步这里。
- `src/theme/antdTheme.ts` 把同一组角色色映射到 Ant Design 的全局与组件 token；改按钮、表格、输入框主题时优先改这里，不要在页面里覆盖 AntD 内部 class。
- 字体使用自托管 Instrument Sans Variable（接近 Anthropic 的几何无衬线气质），中文优先使用 Noto Sans SC；正文 14px，页面标题 28–32px，辅助文字 12px。
- 形状只使用 4 / 8 / 12 / 16 / 24 / full 六档；卡片默认 20–24px、输入框 12px、按钮 full、状态 Chip 8px 或 full。
- 同心圆角采用“外层卡片 24 / 内层面板 16 / 控件 12 / Chip 8”的阶梯；`Input allowClear` 的内层输入区必须透明且不得撑出外层圆角。
- 顶栏在页面顶部始终显示；向下滚动后自动收起、向上滚动或回到顶部时呼出，隐藏时通过 `inert` 防止焦点进入。
- 非根页面在顶栏提供返回上一级入口，返回行为按页面层级执行并保留 URL 中的仓库、筛选和分页上下文。
- 页面专属样式放在 `src/styles/pages.css` 或页面同目录的局部样式文件中，禁止在页面里堆叠新的全局选择器。
- 新增页面优先使用 `PageFrame`、`SectionCard`、`FilterBar`、`DataState`，不要再手写一套页头、空态和错误块。

样式加载顺序由 `src/styles/index.css` 管理：旧 `src/index.css` 被隔离到 `legacy` cascade layer，新的令牌、基础、布局、组件、页面和兼容层不分层加载，因此可以覆盖旧规则与 Ant Design 运行时样式。迁移期不要删除 `legacy` 层，也不要用 `!important` 继续叠加覆盖。

## 页面状态

- 当前仓库、特征集、风险等级、排序、页码与时间粒度放在 URL 中，唯一入口是 `src/state/consoleState.ts`。
- 主题、侧栏状态和最近使用仓库放在 `src/state/preferences.ts`：登录启用时同步 `/me/settings`，接口失败时回落本地存储。
- 页面级草稿使用 `src/hooks/usePersistedSetting.ts`：风险筛选、数据清洗选项和训练集比例会按用户保存并恢复。
- URL 显式参数优先于保存的偏好；分享链接不会被个人设置覆盖。

## 接口与异步

- 所有请求经 `src/api/client.ts`，统一附加令牌、解包响应信封、处理 401。
- 查询使用 `useAsyncResource`，变更操作使用 `useAsyncAction`；不要在页面里重复写取消标志和 loading/error 状态。
- 页面必须区分加载、空、错误、未就绪四种状态。错误要展示可读原因和重试入口，未就绪要说明缺少的接口。

## 页面清单

| 页面 | 入口 | 说明 |
|---|---|---|
| 仓库管理 | `pages/RepositoryListPage.tsx` | 接入、同步、删除、解析进度 |
| 数据集 | `pages/DatasetPage.tsx` | 样本、统计、公开导入、CSV 上传、清洗、SZZ、导出 |
| 风险提交 | `pages/RiskListPage.tsx` | 筛选、排序、分页、导出、进入详情 |
| 提交详情 | `pages/CommitDetailPage.tsx` | 概率、14 维、归因、SZZ、修复建议、源码高亮 |
| 趋势概览 | `pages/DashboardPage.tsx` | 周/月趋势、模块分布、下钻 |
| 模型训练 | `pages/TrainingPage.tsx` | 算法、超参、切分、轮询、曲线、生效切换 |
| 模型管理 | `pages/ModelManagementPage.tsx` | 清单、指标对比、切换、删除 |
| 模型评估/预测 | `pages/ConsolePlaceholders.tsx` | 后端接口未就绪时的阻塞说明 |
| 验收与调试 | `GridCheckPage.tsx` / `DebugPage.tsx` | 验收对照和临时诊断，不进入业务主链路 |

## 已知边界

- 训练接口、评估阈值接口和跨仓库预测接口尚未合并，因此对应页面不伪造结果。
- 只有前端 mock 测试通过不等于端到端完成；涉及新接口时必须用真实后端走查。

## 演示模式

顶栏“演示模式”按钮会在 URL 中加入 `demo=1`，并让训练、评估、预测和模型管理使用集中式前端样例数据（`src/demo/mockConsoleData.ts`）。演示模式始终显示全站标识，不调用缺失接口、不写入后端，也不能作为任务完成或端到端验收证据。关闭后恢复真实接口或阻塞状态。
