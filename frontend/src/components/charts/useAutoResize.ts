import type EChartsReactCore from "echarts-for-react/lib/core";
import { useEffect } from "react";

/**
 * 容器尺寸变化时让 echarts 重新测量。
 *
 * 单靠 `lazyUpdate` 并不够——它只推迟一帧，若此时容器宽度仍为 0 或仍是旧值
 * （全宽布局 + Web 字体加载都会让卡片在挂载后才确定最终宽度），
 * 图表就会保留第一次测到的错误尺寸：坐标轴按旧宽度画，数据图形不出现或错位。
 * 用 ResizeObserver 监听真实尺寸，变一次就 resize 一次，才是可靠的收口。
 */
export function useAutoResize(ref: React.RefObject<EChartsReactCore | null>) {
  useEffect(() => {
    const instance = ref.current?.getEchartsInstance();
    if (!instance) return;
    const container = instance.getDom();
    if (!container) return;

    // 首次挂载后再补一次，覆盖「布局已完成但 echarts 先测了」的情形
    const raf = requestAnimationFrame(() => instance.resize());
    if (typeof ResizeObserver === "undefined") {
      return () => cancelAnimationFrame(raf);
    }

    let lastWidth = container.clientWidth;
    const observer = new ResizeObserver(() => {
      const width = container.clientWidth;
      // 宽度没变就不必重绘，避免与动画叠加造成闪烁
      if (width === lastWidth || width === 0) return;
      lastWidth = width;
      instance.resize();
    });
    observer.observe(container);

    return () => {
      cancelAnimationFrame(raf);
      observer.disconnect();
    };
  }, [ref]);
}
