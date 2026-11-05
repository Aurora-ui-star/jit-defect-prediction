import type { DistributionBin, FeatureDistribution } from "../../api/samples";

interface DistributionCompareProps {
  feature: string;
  before: FeatureDistribution | null;
  after: FeatureDistribution | null;
  /** 清洗尚未执行时的说明 */
  afterReason?: string | null;
}

/** 取两组数据里最大的计数，用于把柱子归一化到同一高度基准。 */
function maxCount(before: FeatureDistribution | null, after: FeatureDistribution | null): number {
  const counts = [...(before?.bins ?? []), ...(after?.bins ?? [])].map((bin) => bin.count);
  return counts.length === 0 ? 0 : Math.max(...counts);
}

/** 桶边界的展示文案：整数不带小数，小数保留两位。 */
function formatEdge(value: number): string {
  return Number.isInteger(value) ? String(value) : value.toFixed(2);
}

/** 把 bin 的 from/to 拼成一个区间标签。 */
function binLabel(bin: DistributionBin): string {
  return `${formatEdge(bin.from)}–${formatEdge(bin.to)}`;
}

/**
 * 清洗前后分布对比图。
 *
 * 用 CSS 并列柱而不是图表库：只需要「同一横轴下两组柱子」这一种表达，
 * 引 ECharts 会让首屏多背 ~940 kB（本项目已有教训：静态引入使首屏从 705 kB 涨到 1.65 MB）。
 *
 * 两组柱子必须共用同一组桶边界才可比——这一点由接口保证（design.md D3），
 * 组件这里只按 `before` 的桶数对齐渲染，桶数不一致时以较少的为准并给出提示。
 */
export function DistributionCompare({
  feature,
  before,
  after,
  afterReason,
}: DistributionCompareProps) {
  if (!before || before.bins.length === 0) {
    return <p className="muted">该特征暂无分布数据。</p>;
  }

  const scale = maxCount(before, after);
  const afterUnavailable = !after || !after.available;
  const usable = Math.min(before.bins.length, after?.bins.length ?? before.bins.length);
  const bins = before.bins.slice(0, usable);
  const afterBins = after?.bins.slice(0, usable) ?? [];

  return (
    <div className="dist">
      <div className="dist-legend">
        <span className="dist-legend-item">
          <i className="dist-swatch is-before" aria-hidden="true" />
          清洗前（{before.total} 条）
        </span>
        {!afterUnavailable && after && (
          <span className="dist-legend-item">
            <i className="dist-swatch is-after" aria-hidden="true" />
            清洗后（{after.total} 条）
          </span>
        )}
      </div>

      <div
        className="dist-plot"
        role="img"
        aria-label={`特征 ${feature} 的清洗前后分布对比`}
      >
        {bins.map((bin, index) => {
          const afterBin = afterBins[index];
          return (
            <div className="dist-group" key={`${bin.from}-${bin.to}`}>
              <div className="dist-bars">
                <span
                  className="dist-bar is-before"
                  style={{ height: `${scale === 0 ? 0 : (bin.count / scale) * 100}%` }}
                  title={`清洗前 ${bin.count} 条`}
                />
                {!afterUnavailable && (
                  <span
                    className="dist-bar is-after"
                    style={{
                      height: `${scale === 0 ? 0 : ((afterBin?.count ?? 0) / scale) * 100}%`,
                    }}
                    title={`清洗后 ${afterBin?.count ?? 0} 条`}
                  />
                )}
              </div>
              <span className="dist-tick">{binLabel(bin)}</span>
            </div>
          );
        })}
      </div>

      {afterUnavailable && (
        <p className="muted">
          {afterReason || "尚未执行清洗，暂无清洗后数据。勾选清洗步骤并执行后可对比。"}
        </p>
      )}
    </div>
  );
}
