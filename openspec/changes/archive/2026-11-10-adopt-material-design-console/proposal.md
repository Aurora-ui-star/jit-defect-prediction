# Proposal

## Why

当前工作台已经完成业务主链路重构，但视觉层仍同时受到旧 `index.css`（约 3300 行）与新令牌体系影响：页面字号、圆角、阴影和密度不统一，侧栏与顶栏更像通用后台，卡片和表格缺少清晰的表面层级。验收前需要一次以 Material 3 语义为参照、仍由 Ant Design 承载交互的视觉重构，让界面在不改变业务行为的前提下形成统一、现代且可扩展的表达。

## What Changes

- 采用 **Material 3-inspired Ant Design**：继续使用 React、Ant Design 与 ECharts，不引入 MUI；以 Material 3 的角色色、tonal surface、形状阶梯、排版层级和状态表达约束 Ant Design 组件。
- 建立单一视觉来源：把 primary / on-primary / primary-container / surface / surface-variant / outline / error 等角色色，以及字号、圆角、间距、elevation 与动效收口到 CSS 变量和 TypeScript 主题。
- 用 CSS Cascade Layers 隔离旧页面样式，新视觉系统成为默认权威层；保留旧样式兼容期间的行为，不再依赖选择器叠加和 `!important` 互相覆盖。
- 重构工作台外壳：导航采用 Material 3 风格的 navigation drawer / rail，顶栏改为 tonal top app bar；保留收起、移动端抽屉、主题切换、演示模式与用户菜单等既有能力。
- 统一页面骨架、卡片、筛选栏、数据表、状态块、按钮层级、风险 Chip 与图表配色；删除或收敛没有语义的细碎字号、渐变和装饰线。
- 更新浅色与夜间模式的完整角色色映射，保证风险、成功、错误、警告语义在两套主题下保持一致，并适配 `prefers-reduced-motion`。
- 完成 1440 / 1024 / 768 三档视觉走查，修复错位、溢出、空间利用不足和字体不统一问题。

## Capabilities

### New Capabilities

无。本变更不引入新的业务能力，只修改现有 Web 工作台的视觉与呈现要求。

### Modified Capabilities

- `web-console`: 增加 Material 3-inspired 视觉系统、响应式导航形态、表面层级、排版与动效要求；现有风险列表、详情、趋势、数据集、模型管理与演示模式的业务语义保持不变。

## Impact

- **前端外壳**：`frontend/src/components/AppLayout.tsx`、`frontend/src/App.tsx`、登录/注册页。
- **视觉系统**：`frontend/src/theme/`、`frontend/src/styles/`、`frontend/src/index.css` 的加载方式。
- **页面与组件**：公共页面骨架、表格、筛选栏、风险 Chip、图表主题，以及仍使用旧 class 的页面兼容层。
- **依赖**：继续使用 Ant Design、ECharts；仅增加自托管 Instrument Sans 字体，不引入 MUI 或其他 UI 框架。
- **明确不改**：后端、数据库、SZZ、训练算法、模型权重、CI 后端配置与任何业务接口契约。
