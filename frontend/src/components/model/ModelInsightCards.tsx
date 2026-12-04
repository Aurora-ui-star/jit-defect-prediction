import { Alert, Tag } from "antd";

import { modelLabel } from "../../api/models";
import type { ModelRun } from "../../api/models";
import { SectionCard } from "../console/SectionCard";
import {
  MODEL_METRIC_COLUMNS,
  metricText,
  modelDisplayName,
} from "../../utils/modelTable";
import { modelOrderIndex } from "../../utils/modelOrder";

interface FeatureSetPair {
  modelType: string;
  expert: ModelRun | null;
  semantic: ModelRun | null;
}

type ComparablePair = FeatureSetPair & {
  expert: ModelRun;
  semantic: ModelRun;
};

function isComparablePair(pair: FeatureSetPair): pair is ComparablePair {
  return pair.expert !== null && pair.semantic !== null;
}

/** 同一算法同一特征集可能训练多次，只取最新一条，避免把历史记录混进对照。 */
function latestRun(runs: ModelRun[]): ModelRun | null {
  return runs.reduce<ModelRun | null>((latest, run) => {
    if (latest === null) return run;
    const latestTime = latest.trained_at ?? "";
    const runTime = run.trained_at ?? "";
    if (runTime !== latestTime) return runTime > latestTime ? run : latest;
    return run.id > latest.id ? run : latest;
  }, null);
}

/** 按算法配对两类特征集：任一侧缺失也保留该算法，交给界面标注「未参与对比」。 */
function buildFeatureSetPairs(models: ModelRun[]): FeatureSetPair[] {
  const grouped = new Map<string, ModelRun[]>();
  for (const model of models) {
    const runs = grouped.get(model.model_type) ?? [];
    runs.push(model);
    grouped.set(model.model_type, runs);
  }

  return [...grouped.entries()]
    .map(([modelType, runs]) => ({
      modelType,
      expert: latestRun(runs.filter((run) => run.feature_set === "kamei14")),
      semantic: latestRun(
        runs.filter((run) => run.feature_set === "kamei14+semantic"),
      ),
    }))
    .sort((left, right) => {
      const leftIndex = modelOrderIndex(left.modelType);
      const rightIndex = modelOrderIndex(right.modelType);
      if (leftIndex === -1 && rightIndex === -1) {
        return left.modelType.localeCompare(right.modelType);
      }
      return leftIndex - rightIndex;
    });
}

type DeltaTone = "up" | "down" | "flat" | "none";

function deltaMeta(delta: number | null): { text: string; tone: DeltaTone } {
  if (delta === null) return { text: "—", tone: "none" };
  if (Math.abs(delta) < 0.0005) return { text: "持平", tone: "flat" };
  return {
    text: `${delta > 0 ? "+" : ""}${delta.toFixed(3)}`,
    tone: delta > 0 ? "up" : "down",
  };
}

/** 语义特征增益：同一算法在两类特征集上的指标对照。 */
export function FeatureSetGainCard({ models }: { models: ModelRun[] }) {
  const pairs = buildFeatureSetPairs(models);
  const comparable = pairs.filter(isComparablePair);
  const aucComparable = comparable.filter(
    (pair) => pair.expert.auc !== null && pair.semantic.auc !== null,
  );
  const aucWins = aucComparable.filter(
    (pair) => (pair.semantic.auc ?? 0) > (pair.expert.auc ?? 0),
  ).length;
  const singleSided = pairs.length - comparable.length;

  return (
    <SectionCard
      title="语义特征增益"
    >
      <div className="feature-compare-summary">
        <div className="stat-tile">
          <span className="stat-tile-label">可比算法</span>
          <span className="stat-tile-value">{comparable.length}</span>
          <span className="stat-tile-hint">
            共 {pairs.length} 个算法有模型记录
          </span>
        </div>
        <div className="stat-tile">
          <span className="stat-tile-label">AUC 提升</span>
          <span className="stat-tile-value">
            {aucWins} / {aucComparable.length}
          </span>
          <span className="stat-tile-hint">仅统计两侧 AUC 均可用的算法</span>
        </div>
        <div className="stat-tile">
          <span className="stat-tile-label">单侧缺失</span>
          <span className="stat-tile-value">{singleSided}</span>
          <span className="stat-tile-hint">
            缺一侧时只展示已有结果，不计算差值
          </span>
        </div>
      </div>

      {comparable.length === 0 && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 16 }}
          message="当前没有算法同时具备两类特征集记录，只能查看单侧结果。请在训练页用同一批算法分别训练两类特征集。"
        />
      )}

      <div className="feature-compare-meta">
        <span className="feature-compare-legend">
          <span>
            <i className="feature-compare-dot is-expert" />
            仅专家特征
          </span>
          <span>
            <i className="feature-compare-dot is-semantic" />
            专家 + 语义
          </span>
          <span>
            <i className="feature-compare-dot is-delta" />
            差值
          </span>
        </span>
      </div>

      <div className="feature-compare-grid">
        {pairs.map((pair) => {
          const both = isComparablePair(pair);
          return (
            <article
              className="feature-compare-card"
              key={pair.modelType}
              aria-label={`${modelLabel(pair.modelType)} 特征集对比`}
            >
              <header className="feature-compare-card-head">
                <div>
                  <h3 className="feature-compare-card-title">
                    {modelLabel(pair.modelType)} · 特征集对照
                  </h3>
                </div>
                <Tag color={both ? "green" : "orange"}>
                  {both ? "可对比" : "单侧"}
                </Tag>
              </header>

              <div className="feature-compare-metrics">
                {MODEL_METRIC_COLUMNS.map((column) => {
                  const left = pair.expert?.[column.key] ?? null;
                  const right = pair.semantic?.[column.key] ?? null;
                  const delta =
                    left !== null && right !== null ? right - left : null;
                  const meta = deltaMeta(delta);
                  return (
                    <div className="feature-compare-metric" key={column.key}>
                      <span className="feature-compare-metric-label">
                        {column.label}
                      </span>
                      <div className="feature-compare-values">
                        <span
                          className="feature-compare-value is-expert"
                          title="仅专家特征"
                        >
                          {metricText(left)}
                        </span>
                        <span className="feature-compare-arrow" aria-hidden="true">
                          →
                        </span>
                        <span
                          className="feature-compare-value is-semantic"
                          title="专家 + 语义"
                        >
                          {metricText(right)}
                        </span>
                        <span
                          className={`feature-compare-delta is-${meta.tone}`}
                        >
                          {meta.text}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>

              {!both && (
                <p className="feature-compare-missing">
                  {pair.expert
                    ? "专家 + 语义：未参与对比，该算法尚无含语义特征集的模型记录。"
                    : "仅专家特征：未参与对比，该算法尚无专家特征集的模型记录。"}
                </p>
              )}
            </article>
          );
        })}
      </div>
    </SectionCard>
  );
}

/** 多模型对比：把勾选的模型按指标横向排开。 */
export function MultiModelCompareCard({
  models,
  selected,
}: {
  models: ModelRun[];
  selected: number[];
}) {
  const picked = models.filter((model) => selected.includes(model.id));
  /**
   * 未评估的模型不参与指标对比。
   *
   * 训练只产出模型、不算指标，指标要用户到评估页确认才有。这里原来直接读
   * `model[column.key]`，于是「未评估」的模型也会把库里残留的旧指标值显示出来——
   * 上方表格明明写着「待评估」，下面却给出了 AUC 和 Popt，两处说法相反。
   * 数字比「待评估」更让人相信，用户会拿一组没确认过的数去下结论。
   */
  const rows = MODEL_METRIC_COLUMNS.map((column) => ({
    key: column.key,
    label: column.label,
    hint: column.hint,
    values: picked.map((model) => ({
      id: model.id,
      name: modelDisplayName(model),
      value: model.evaluated_at ? model[column.key] : null,
      pending: !model.evaluated_at,
    })),
  }));
  const pendingCount = picked.filter((model) => !model.evaluated_at).length;

  return (
    <SectionCard
      title="多模型对比"
      extra={
        pendingCount > 0 ? (
          <span className="muted">其中 {pendingCount} 个还没评估，指标留空</span>
        ) : undefined
      }
    >
      {picked.length < 2 ? (
        <p className="muted">请选择至少 2 个模型进行对比。</p>
      ) : (
        <div className="compare-wrap">
          <table className="compare-table">
            <thead>
              <tr>
                <th>指标</th>
                {picked.map((model) => (
                  <th key={model.id}>
                    {modelLabel(model.model_type)}
                    <span className="compare-sub">{modelDisplayName(model)}</span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.key}>
                  <th scope="row">
                    {row.label}
                    <span className="compare-hint">{row.hint}</span>
                  </th>
                  {row.values.map((item) => (
                    <td key={item.id}>
                      {item.pending ? (
                        <span className="muted">待评估</span>
                      ) : (
                        metricText(item.value)
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </SectionCard>
  );
}
