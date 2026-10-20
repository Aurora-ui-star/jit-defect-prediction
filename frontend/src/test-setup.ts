/**
 * 测试环境初始化（vitest setupFiles）。
 *
 * antd 的响应式栅格与部分组件依赖 `window.matchMedia`，而 jsdom 未实现它，
 * 缺少时渲染会抛 `TypeError: window.matchMedia is not a function`。
 * 这里补一个最小可用实现：始终返回「不匹配」，足以让组件正常挂载。
 */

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
