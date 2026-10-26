# frontend —— 可视化前端

即时软件缺陷预测系统的可视化工作台。技术栈为 React + TypeScript + Vite，
界面组件使用 Ant Design，趋势图使用 ECharts，测试使用 Vitest。

## 目录结构

```text
frontend/
├── src/
│   ├── App.tsx                 # 页面视图、查询参数同步、浅色/深色主题
│   ├── api/                    # 统一响应信封、接口客户端与数据契约
│   ├── components/             # 工作台布局、表格、风险标签、SHAP 贡献图
│   ├── pages/                  # 仓库管理、风险列表、提交详情、趋势概览
│   ├── theme/tokens.ts         # 颜色、间距与字体令牌
│   └── index.css               # 全局视觉体系与响应式布局
├── index.html
├── vite.config.ts              # /api 代理与 Vitest 配置
├── eslint.config.js
└── package.json
```

## 常用命令

```bash
npm install
npm run dev        # 开发服务器 http://localhost:5173
npm run lint       # ESLint
npm run test       # Vitest（CI 中使用 npm run test -- --run）
npm run build      # TypeScript 检查 + 生产构建
```

开发服务器把 `/api` 反向代理到 `http://127.0.0.1:8000`，本地联调时先启动后端。
部署或分离部署时可用环境变量 `VITE_API_BASE_URL` 覆盖接口前缀。

## 页面状态

| 页面 | 对接接口 | 当前状态 |
|------|----------|----------|
| 仓库管理页 | API-01 / API-02 | 已实现接入、状态轮询、重新分析与列表概览 |
| 风险列表页 | API-03 | 已实现筛选、排序、分页、空状态与详情跳转 |
| 提交详情页 | API-04 | 已实现风险结论、SHAP 归因、自然语言说明与 14 维特征 |
| 趋势概览 | API-05 | 已实现 ISO 周 / 自然月切换、关键指标与双图 |

## 交互与主题

- 桌面端侧栏可收起为图标栏，状态保存在 `localStorage`。
- 移动端自动切换为横向导航，不提供收起操作。
- 默认使用浅色纯色工作台，可通过侧栏按钮切换深色模式；选择会持久化。
- 页面视图写入查询参数，浏览器前进/后退可恢复仓库、风险列表和提交详情。
- 趋势看板在“无提交”“缺陷标注全为 0”“请求失败”三种情况下分别展示提示。

## 尚未实现

- 风险清单 CSV 导出（依赖后端导出接口）。
- 按模块的风险分布（依赖“提交 → 模块”数据模型）。
- 模型评估对比、代码行级可疑定位、修复建议展示。
