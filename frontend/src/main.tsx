import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@ant-design/v5-patch-for-react-19";

// Inter 自托管：浏览器按 unicode-range 只取需要的子集（latin 约 48 kB）。
// 数字与拉丁字母用它，中文回落雅黑 UI / 苹方 —— 见 index.css 的 --font。
import "@fontsource-variable/inter";
import App from "./App";
import "./index.css";
// 新工作台样式在旧样式之后加载：迁移中的页面继续使用旧选择器，
// 已迁移页面只消费新的语义 class 与设计令牌。
import "./styles/index.css";

const container = document.getElementById("root");
if (container) {
  createRoot(container).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
}
