/// <reference types="vitest/config" />
// @ts-nocheck - Vite 配置在 Node 环境执行，证书读取使用 Node 内置模块
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { readFileSync } from "node:fs";

/**
 * 开发环境 HTTPS：证书文件由本地生成并已被 .gitignore 的 *.pem 规则忽略。
 * 证书文件缺失时退回 HTTP，避免其他开发机或 CI 被本地证书绑定。
 */
function loadHttps() {
  try {
    return {
      key: readFileSync(new URL("./certs/dev-key.pem", import.meta.url)),
      cert: readFileSync(new URL("./certs/dev-cert.pem", import.meta.url)),
    };
  } catch {
    return undefined;
  }
}

// 开发时把 /api 反向代理到后端，避免跨域；见《产品设计文档》部署图。
export default defineConfig({
  plugins: [react()],
  server: {
    https: loadHttps(),
    port: 5173,
    // 纯函数单测放在仓库根的 unit_test/tests/frontend，需要允许读取上一级目录。
    fs: {
      allow: [".."],
    },
    proxy: {
      "/api": {
        // 用 127.0.0.1 而非 localhost：Node 会把 localhost 优先解析为 IPv6(::1)，
        // 而 uvicorn 默认绑定的是 IPv4 的 127.0.0.1，用 localhost 会代理失败。
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  test: {
    // 默认 node 环境跑纯逻辑单测；需要 DOM 的组件测试在文件头用
    // `// @vitest-environment jsdom` 单独声明，避免整体变慢。
    environment: "node",
    // 组件测试在 src 下；纯函数单测按要求放在仓库根的 unit_test/tests/frontend。
    include: ["src/**/*.test.{ts,tsx}", "../unit_test/tests/frontend/**/*.test.ts"],
    // antd 依赖 matchMedia / ResizeObserver，jsdom 未实现，需在 setup 里补齐
    setupFiles: ["./src/test-setup.ts"],
    // 默认 5s 对驱动 antd 下拉的交互用例不够：CI 机器比本地慢，
    // 一次「翻页 + 切换筛选」的用例实测会超 5s 而超时失败（断言本身是对的）。
    testTimeout: 20000,
  },
});
