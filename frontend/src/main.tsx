import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

// Inter 自托管：浏览器按 unicode-range 只取需要的子集（latin 约 48 kB）。
// 数字与拉丁字母用它，中文回落雅黑 UI / 苹方 —— 见 index.css 的 --font。
import "@fontsource-variable/inter";
import App from "./App";
import "./index.css";

const container = document.getElementById("root");
if (container) {
  createRoot(container).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
}
