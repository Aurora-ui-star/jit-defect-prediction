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
| `npm run test -- --run` | 47 个测试文件、341 个用例全部通过 |
| `npm run build` | 通过；CSS 约 112 kB，Instrument Sans 仅打包 latin 子集 |
| `openspec validate adopt-material-design-console --strict` | 通过 |

### 页面级横向溢出检查

使用 Playwright 遍历仓库管理、风险列表、提交详情、趋势、数据集、训练、模型管理、评估、预测、九宫格自检和调试台，在 1440 / 1024 / 768 三档视口检查 `document.documentElement.scrollWidth - window.innerWidth`：

- 33 个页面/视口组合全部为 0，没有页面级横向溢出。
- 模型清单的宽表仍保留表格内部横向滚动，避免压缩指标列或隐藏指标。

## 视觉走查

| 范围 | 结果 |
|---|---|
| 1440 桌面布局 | 导航展开态、浮动 drawer、tonal top app bar、页面标题与卡片层级一致 |
| 1024 窄桌面 | 风险页筛选与结果改为上下排列；详情页侧栏卡片下移；没有截断 |
| 768 移动布局 | 侧栏进入 modal drawer；风险表隐藏作者与时间列；训练与数据集卡片单列 |
| 导航收起 | 280px drawer 收起为 88px rail，图标、选中态、标题提示和运行状态仍可用 |
| 移动导航 | 打开、Esc 关闭、点击导航项关闭；抽屉内不再重复品牌头 |
| 浅色主题 | 冷白页面、纯白卡片、明亮皇家蓝主色、tonal KPI 与状态 Chip |
| 夜间主题 | 深海军蓝背景，卡片与页面有层级差异，文字、图表、表格和弹层可读 |
| 登录页 | 冷白背景、tonal 装饰面、圆角 24px 登录卡和 primary 按钮 |
| 演示模式 | 顶栏红色“演示数据”Chip、全局提示条和页面内标识一致 |
| 页面表面层级 | 页面使用更深的冷蓝底，普通卡片、KPI、指标卡和侧栏使用独立浅色表面，避免与背景混色 |
| 顶栏对齐 | 顶栏与演示条的左右外缘对齐内容区，而不是贴住 app 主列边缘 |
| 表格对齐 | 文本左对齐；概率、指标右对齐；状态、时间和操作居中；操作按钮不换行 |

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

## 已知边界

- 旧 `src/index.css` 仍作为 legacy layer 保留，迁移期用于未完全拆分的页面规则；没有删除历史样式，避免影响并行功能 PR。
- Ant Design 表格内部的必要覆盖仍使用少量 `!important`，页面层不再新增 `!important`。
- 模型管理宽表在 1440 下仍需表格内横向滚动；这是保留全部 6 个指标的取舍。
- 本 change 不修改任何后端、接口、训练、评估、预测或 SZZ 行为。
- PR #55 的功能重构与 CI 测试稳定性修复在独立分支处理，本 change 只负责视觉体系。
