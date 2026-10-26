/**
 * ECharts 按需注册。
 *
 * 不直接 `import ReactECharts from "echarts-for-react"` —— 那样会把整包 echarts
 * 打进产物（约 +600 kB）。这里只注册看板用到的折线、柱状与必要组件。
 */
import { BarChart, LineChart } from "echarts/charts";
import {
  AriaComponent,
  GridComponent,
  LegendComponent,
  TitleComponent,
  TooltipComponent,
} from "echarts/components";
import * as echarts from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";

echarts.use([
  LineChart,
  BarChart,
  AriaComponent,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  TitleComponent,
  CanvasRenderer,
]);

export { echarts };
