import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@ant-design/v5-patch-for-react-19";

import App from "./App";
import { ErrorBoundary } from "./components/ErrorBoundary";
// 旧样式由 styles/index.css 放进 legacy layer，新 Material 3 语义层拥有覆盖权。
import "./styles/index.css";

const container = document.getElementById("root");
if (container) {
  createRoot(container).render(
    <StrictMode>
      <ErrorBoundary>
        <App />
      </ErrorBoundary>
    </StrictMode>,
  );
}
