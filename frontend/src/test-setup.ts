/**
 * 测试环境初始化（vitest setupFiles）。
 *
 * antd 的响应式栅格与部分组件依赖 `window.matchMedia`，而 jsdom 未实现它，
 * 缺少时渲染会抛 `TypeError: window.matchMedia is not a function`。
 * 这里补一个最小可用实现：始终返回「不匹配」，足以让组件正常挂载。
 */

import { configure } from "@testing-library/dom";

/**
 * `findBy*` / `waitFor` 的轮询上限。
 *
 * 默认只有 1 秒。本机跑很快，但 CI 上同一份代码要慢 3~5 倍
 * （同一文件本地 33 秒、CI 71 秒），曾经出现过「本地 15 条全过、
 * CI 挂一条 DatasetPage」——那条用例断言分布图说明文字，
 * 而页面要等两个分布请求都回来才渲染，1 秒不够就找不到。
 *
 * 调到 5 秒：仍然有界，真卡住还是会失败，但不会因为机器慢就随机红。
 * 注意它只影响「等条件成立」的上限，不影响 vitest 的 testTimeout。
 */
configure({ asyncUtilTimeout: 5000 });

if (typeof window !== "undefined" && typeof window.matchMedia !== "function") {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    value: (query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }),
  });
}

// antd 的 Table 在测量列宽时会读取 ResizeObserver；jsdom 未实现，补空壳避免报错
if (typeof globalThis.ResizeObserver === "undefined") {
  globalThis.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
}
