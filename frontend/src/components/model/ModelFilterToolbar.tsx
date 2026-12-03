import { Button, Checkbox, Segmented, Select, Switch } from "antd";

import type { MetricKey } from "../../api/models";
import { MODEL_METRIC_COLUMNS } from "../../utils/modelTable";
import { FEATURE_SET_LABELS } from "../../utils/featureSet";

export type AlgorithmCategory = "all" | "classic" | "deep";
/** 特征集筛选：三种口径统一命名，与训练页、表格里的说法保持一致。 */
export type FeatureSetFilter = "all" | "kamei14" | "semantic" | "kamei14+semantic";
/** 模型来源：仓库模型 / 全局模型 / 数据集模型。 */
export type ModelSourceKind = "repo" | "global" | "dataset";

export interface RepositoryFilterOption {
  value: string;
  label: string;
}

interface ModelFilterToolbarProps {
  sourceKind?: ModelSourceKind;
  onSourceKindChange?: (value: ModelSourceKind) => void;
  /** 来源下拉的选项：仓库模型时是仓库，数据集模型时是已导入的数据集。 */
  sourceOptions?: RepositoryFilterOption[];
  sourceValue?: string;
  onSourceChange?: (value: string) => void;
  sourcePlaceholder?: string;
  sourceDisabled?: boolean;
  algorithmCategory: AlgorithmCategory;
  onAlgorithmCategoryChange: (value: AlgorithmCategory) => void;
  featureSetFilter: FeatureSetFilter;
  onFeatureSetFilterChange: (value: FeatureSetFilter) => void;
  visibleMetrics?: MetricKey[];
  onVisibleMetricsChange?: (value: MetricKey[]) => void;
  showHistory: boolean;
  onShowHistoryChange: (value: boolean) => void;
  hiddenHistoryCount: number;
  onReset: () => void;
}

/** 模型相关页面共用的一套筛选栏，保证评估页与模型管理页的交互一致。 */
export function ModelFilterToolbar({
  sourceKind,
  onSourceKindChange,
  sourceOptions,
  sourceValue,
  onSourceChange,
  sourcePlaceholder,
  sourceDisabled,
  algorithmCategory,
  onAlgorithmCategoryChange,
  featureSetFilter,
  onFeatureSetFilterChange,
  visibleMetrics,
  onVisibleMetricsChange,
  showHistory,
  onShowHistoryChange,
  hiddenHistoryCount,
  onReset,
}: ModelFilterToolbarProps) {
  return (
    <div className="model-filter-toolbar">
      <div className="model-filter-row">
        {sourceKind && onSourceKindChange && (
          <>
            <div className="model-filter-control">
              <span className="filter-label">来源</span>
              <Segmented
                size="small"
                value={sourceKind}
                onChange={(value) =>
                  onSourceKindChange(value as ModelSourceKind)
                }
                options={[
                  { value: "repo", label: "仓库模型" },
                  { value: "global", label: "全局模型" },
                  { value: "dataset", label: "数据集模型" },
                ]}
              />
            </div>
            <div className="model-filter-control model-filter-repository">
              <Select
                value={sourceValue}
                onChange={onSourceChange}
                options={sourceOptions}
                disabled={sourceDisabled}
                placeholder={sourcePlaceholder}
                popupMatchSelectWidth={false}
                aria-label="按来源筛选模型"
              />
            </div>
          </>
        )}
        <div className="model-filter-control">
          <span className="filter-label">算法类别</span>
          <Segmented
            size="small"
            value={algorithmCategory}
            onChange={(value) => onAlgorithmCategoryChange(value as AlgorithmCategory)}
            options={[
              { value: "all", label: "全部" },
              { value: "classic", label: "经典机器学习" },
              { value: "deep", label: "深度学习" },
            ]}
          />
        </div>
        <div className="model-filter-control">
          <span className="filter-label">特征集</span>
          <Segmented
            size="small"
            value={featureSetFilter}
            onChange={(value) => onFeatureSetFilterChange(value as FeatureSetFilter)}
            options={[
              { value: "all", label: "全部" },
              { value: "kamei14", label: FEATURE_SET_LABELS.kamei14 },
              { value: "semantic", label: FEATURE_SET_LABELS.semantic },
              {
                value: "kamei14+semantic",
                label: FEATURE_SET_LABELS["kamei14+semantic"],
              },
            ]}
          />
        </div>
      </div>

      <div className="model-filter-row model-filter-row-secondary">
        {visibleMetrics && onVisibleMetricsChange && (
          <div className="model-filter-control model-filter-metrics">
            <span className="filter-label">显示指标</span>
            <Checkbox.Group
              value={visibleMetrics}
              onChange={(values) => onVisibleMetricsChange(values as MetricKey[])}
              options={MODEL_METRIC_COLUMNS.map((item) => ({
                value: item.key,
                label: item.label,
              }))}
            />
          </div>
        )}
        <div className="model-filter-actions">
          <label className="filter-check">
            <Switch
              size="small"
              checked={showHistory}
              onChange={onShowHistoryChange}
              aria-label="显示历史全部模型"
            />
            <span className="muted">
              显示历史全部模型
              {hiddenHistoryCount > 0 && !showHistory
                ? `（隐藏 ${hiddenHistoryCount} 条）`
                : ""}
            </span>
          </label>
          <Button type="link" size="small" onClick={onReset}>
            重置筛选
          </Button>
        </div>
      </div>
    </div>
  );
}
