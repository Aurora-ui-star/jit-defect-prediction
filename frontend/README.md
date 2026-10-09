# frontend —— 可视化前端

即时软件缺陷预测系统的前端。技术栈 React + TypeScript + Vite，见《产品设计文档》「四、概要设计」。

## 目录结构

```
frontend/
├── src/
│   ├── main.tsx            # 应用入口
│   ├── App.tsx             # 环境校验页（后端连通性 + 风险等级映射示例）
│   ├── api/client.ts       # 统一响应信封的接口客户端
│   ├── utils/risk.ts       # 风险等级映射（与后端阈值一致）
│   └── utils/risk.test.ts  # 单元测试
├── index.html
├── vite.config.ts          # 含 /api 反向代理与 vitest 配置
├── eslint.config.js
└── package.json
```

## 常用命令

```bash
npm install
npm run dev        # 开发服务器 http://localhost:5173
npm run lint       # ESLint
npm run test       # Vitest（CI 里用 npm run test -- --run）
npm run build      # 类型检查 + 生产构建
```

开发服务器把 `/api` 反向代理到 `http://localhost:8000`，因此本地先启动后端即可联调。
部署或分离部署时可用环境变量 `VITE_API_BASE_URL` 覆盖接口前缀。

## 页面规划

按《产品设计文档》「1.5 可视化前端」：

| 页面 | 对接接口 | 状态 |
|------|---------|------|
| 仓库管理页 | API-01 / API-02 | 待实现 |
| 风险列表页 | API-03 | 待实现 |
| 提交详情页 | API-04 | 待实现 |
| 趋势看板 | API-05 / API-06 | 待实现 |

当前仅提供环境校验页，确认前后端与数据库连通。
