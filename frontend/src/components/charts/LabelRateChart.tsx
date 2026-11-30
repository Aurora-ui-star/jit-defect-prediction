import type { LabelBucket } from "../../api/samples";

interface LabelRateChartProps {
  buckets: LabelBucket[];
}

/** 折线区的内边距（SVG 坐标系内），留出左侧刻度与底部年份标签的位置。 */
const PAD = { top: 12, right: 12, bottom: 26, left: 38 };
const WIDTH = 640;
const HEIGHT = 190;

/**
 * 按年正例率折线。
 *
 * 关键口径：`positive_rate` 为 null 的年份（无已标注样本）**不画成 0**，
 * 而是把折线断开并画一个空心点。若把「无数据」当成 0，整条曲线会出现假谷底，
 * 而这条曲线正是「不同年份缺陷密度不同」的证据。
 */
export function LabelRateChart({ buckets }: LabelRateChartProps) {
  if (buckets.length === 0) {
    return <p className="muted">该仓库暂无按年的标签统计。</p>;
  }

  const plotW = WIDTH - PAD.left - PAD.right;
  const plotH = HEIGHT - PAD.top - PAD.bottom;
  const stepX = buckets.length > 1 ? plotW / (buckets.length - 1) : 0;

  const xOf = (index: number) =>
    buckets.length > 1 ? PAD.left + index * stepX : PAD.left + plotW / 2;
  const yOf = (rate: number) => PAD.top + plotH * (1 - rate);

  // 折线按「连续有值的片段」拆开：null 处断开，不让曲线跨过空缺年份
  const segments: { x: number; y: number }[][] = [];
  let current: { x: number; y: number }[] = [];
  buckets.forEach((bucket, index) => {
    if (bucket.positive_rate === null) {
      if (current.length > 1) segments.push(current);
      current = [];
      return;
    }
    current.push({ x: xOf(index), y: yOf(bucket.positive_rate) });
  });
  if (current.length > 1) segments.push(current);

  const average = (() => {
    const valid = buckets.filter((b) => b.positive_rate !== null);
    if (valid.length === 0) return null;
    const labeled = valid.reduce((sum, b) => sum + b.labeled, 0);
    const defects = valid.reduce((sum, b) => sum + b.defects, 0);
    return labeled === 0 ? null : defects / labeled;
  })();

  return (
    <svg
      className="label-rate"
      viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      role="img"
      aria-label="按年缺陷正例率折线"
    >
      {/* 0% / 50% / 100% 三条参考线，便于估读 */}
      {[0, 0.5, 1].map((rate) => (
        <g key={rate}>
          <line
            x1={PAD.left}
            x2={WIDTH - PAD.right}
            y1={yOf(rate)}
            y2={yOf(rate)}
            className="label-rate-grid"
          />
          <text x={PAD.left - 8} y={yOf(rate) + 4} className="label-rate-axis" textAnchor="end">
            {Math.round(rate * 100)}%
          </text>
        </g>
      ))}

      {segments.map((points, index) => (
        <polyline
          key={index}
          className="label-rate-line"
          points={points.map((p) => `${p.x},${p.y}`).join(" ")}
        />
      ))}

      {buckets.map((bucket, index) => (
        <g key={bucket.period}>
          {bucket.positive_rate === null ? (
            <circle
              cx={xOf(index)}
              cy={yOf(0)}
              r={3}
              className="label-rate-dot is-empty"
              aria-label={`${bucket.period} 无已标注样本`}
            />
          ) : (
            <circle
              cx={xOf(index)}
              cy={yOf(bucket.positive_rate)}
              r={3.4}
              className="label-rate-dot"
              aria-label={`${bucket.period} 正例率 ${(bucket.positive_rate * 100).toFixed(1)}%`}
            />
          )}
          <text x={xOf(index)} y={HEIGHT - 8} className="label-rate-axis" textAnchor="middle">
            {bucket.period}
          </text>
        </g>
      ))}

      {average !== null && (
        <line
          x1={PAD.left}
          x2={WIDTH - PAD.right}
          y1={yOf(average)}
          y2={yOf(average)}
          className="label-rate-avg"
        />
      )}
    </svg>
  );
}

/**
 * 按年正例率图表的统一解释。
 *
 * 数据集页与仓库管理页都有这张图，文案必须一致，否则同一张图在两处说法不同，
 * 用户会怀疑看到的是两份数据。因此抽成组件，两页共用。
 */
export function LabelRateTip() {
  return (
    <>
      <p>
        把提交按提交年份分组，算每一年里缺陷提交占该年已标注提交的比例。
        曲线往上走，说明这一年的改动更容易引入缺陷。
      </p>
      <p>
        横轴是年份，纵轴是比例。某一年没有已标注提交时，那个点画成空心并断开折线，
        免得看起来像比例掉到了 0。
      </p>
      <p>年份从左往右递增。只有一个年份有数据时没有折线，属于正常情况。</p>
    </>
  );
}
