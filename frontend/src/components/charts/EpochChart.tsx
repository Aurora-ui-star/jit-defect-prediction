import type { EpochPoint } from "../../api/training";

interface EpochChartProps {
  /** 逐轮记录；为空数组表示该算法没有轮次概念 */
  history: EpochPoint[];
  /** 模型显示名，用于无障碍标签 */
  label: string;
}

const PAD = { top: 14, right: 40, bottom: 24, left: 42 };
const WIDTH = 560;
const HEIGHT = 180;

/** 取一段有值数据的极值；全为空时返回 null。 */
function extent(values: (number | null)[]): [number, number] | null {
  const nums = values.filter((v): v is number => v !== null && Number.isFinite(v));
  if (nums.length === 0) return null;
  const min = Math.min(...nums);
  const max = Math.max(...nums);
  return min === max ? [min - 0.5, max + 0.5] : [min, max];
}

/** 把「有点 + 有空洞」的序列拆成若干连续片段，空洞处断开不连线。 */
function toSegments(
  points: { x: number; y: number | null }[],
): { x: number; y: number }[][] {
  const segments: { x: number; y: number }[][] = [];
  let current: { x: number; y: number }[] = [];
  for (const point of points) {
    if (point.y === null) {
      if (current.length > 1) segments.push(current);
      current = [];
      continue;
    }
    current.push({ x: point.x, y: point.y });
  }
  if (current.length > 1) segments.push(current);
  return segments;
}

/**
 * 逐轮训练曲线（loss + val_auc 双轴）。
 *
 * 两个量纲差别很大（loss 常在 0.1~0.7，AUC 在 0.5~0.95），共用一根轴会把其中一条压平，
 * 所以分别归一化、各用一条轴，并在图上标出两条轴的取值范围。
 *
 * 用 SVG 手绘而不是图表库：只为两种曲线引 ECharts 会让首屏多背 ~940 kB。
 */
export function EpochChart({ history, label }: EpochChartProps) {
  if (history.length === 0) {
    return (
      <p className="muted">
        该算法无逐轮曲线——只有深度模型按轮次训练，经典模型一次拟合完成。
      </p>
    );
  }

  const plotW = WIDTH - PAD.left - PAD.right;
  const plotH = HEIGHT - PAD.top - PAD.bottom;
  const epochs = history.map((point) => point.epoch);
  const minEpoch = Math.min(...epochs);
  const maxEpoch = Math.max(...epochs);
  const span = maxEpoch - minEpoch || 1;

  const lossExtent = extent(history.map((p) => p.loss));
  const aucExtent = extent(history.map((p) => p.val_auc));

  const xOf = (epoch: number) => PAD.left + ((epoch - minEpoch) / span) * plotW;
  const yLoss = (value: number | null) =>
    value === null || lossExtent === null
      ? null
      : PAD.top + plotH * (1 - (value - lossExtent[0]) / (lossExtent[1] - lossExtent[0]));
  const yAuc = (value: number | null) =>
    value === null || aucExtent === null
      ? null
      : PAD.top + plotH * (1 - (value - aucExtent[0]) / (aucExtent[1] - aucExtent[0]));

  const lossSegments = toSegments(history.map((p) => ({ x: xOf(p.epoch), y: yLoss(p.loss) })));
  const aucSegments = toSegments(history.map((p) => ({ x: xOf(p.epoch), y: yAuc(p.val_auc) })));

  return (
    <div className="epoch-chart">
      <div className="epoch-legend">
        <span className="epoch-legend-item">
          <i className="epoch-swatch is-loss" aria-hidden="true" />
          训练损失
          {lossExtent && (
            <em>
              {lossExtent[0].toFixed(3)}–{lossExtent[1].toFixed(3)}
            </em>
          )}
        </span>
        <span className="epoch-legend-item">
          <i className="epoch-swatch is-auc" aria-hidden="true" />
          验证 AUC
          {aucExtent && (
            <em>
              {aucExtent[0].toFixed(3)}–{aucExtent[1].toFixed(3)}
            </em>
          )}
        </span>
      </div>

      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        className="epoch-svg"
        role="img"
        aria-label={`${label} 的逐轮训练曲线，共 ${history.length} 轮`}
      >
        <line
          x1={PAD.left}
          x2={WIDTH - PAD.right}
          y1={PAD.top + plotH}
          y2={PAD.top + plotH}
          className="epoch-axis"
        />
        <line
          x1={PAD.left}
          x2={PAD.left}
          y1={PAD.top}
          y2={PAD.top + plotH}
          className="epoch-axis"
        />

        {lossSegments.map((points, index) => (
          <polyline
            key={`loss-${index}`}
            className="epoch-line is-loss"
            points={points.map((p) => `${p.x},${p.y}`).join(" ")}
          />
        ))}
        {aucSegments.map((points, index) => (
          <polyline
            key={`auc-${index}`}
            className="epoch-line is-auc"
            points={points.map((p) => `${p.x},${p.y}`).join(" ")}
          />
        ))}

        <text x={PAD.left - 6} y={PAD.top + 4} className="epoch-axis-text" textAnchor="end">
          损失
        </text>
        <text
          x={WIDTH - PAD.right + 6}
          y={PAD.top + 4}
          className="epoch-axis-text"
          textAnchor="start"
        >
          AUC
        </text>

        <text
          x={PAD.left}
          y={HEIGHT - 6}
          className="epoch-axis-text"
          textAnchor="start"
        >
          第 {minEpoch} 轮
        </text>
        <text
          x={WIDTH - PAD.right}
          y={HEIGHT - 6}
          className="epoch-axis-text"
          textAnchor="end"
        >
          第 {maxEpoch} 轮
        </text>
      </svg>
    </div>
  );
}
