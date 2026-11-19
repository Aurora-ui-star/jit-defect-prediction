import { Button, Checkbox, Segmented, Select, Switch } from "antd";

import type { MetricKey } from "../../api/models";
import { MODEL_METRIC_COLUMNS } from "../../utils/modelTable";

export type AlgorithmCategory = "all" | "classic" | "deep";
export type FeatureSetFilter = "all" | "kamei14" | "kamei14+semantic";
export type ModelSourceFilter = "all" | "repository" | "global" | "public_dataset";

export interface RepositoryFilterOption {
  value: string;
  label: string;
}

interface ModelFilterToolbarProps {
  repositoryOptions?: RepositoryFilterOption[];
  repositoryValue?: string;
  onRepositoryChange?: (value: string) => void;
  /** 仓库控件的标题：评估页是“当前仓库”，模型管理页是仓库筛选。 */
  repositoryLabel?: string;
  /** 非仓库来源下禁用仓库筛选（仅模型管理页需要）。 */
  repositoryDisabled?: boolean;
  algorithmCategory: AlgorithmCategory;
  onAlgorithmCategoryChange: (value: AlgorithmCategory) => void;
  featureSetFilter: FeatureSetFilter;
  onFeatureSetFilterChange: (value: FeatureSetFilter) => void;
  sourceFilter: ModelSourceFilter;
  onSourceFilterChange: (value: ModelSourceFilter) => void;
  visibleMetrics: MetricKey[];
  onVisibleMetricsChange: (value: MetricKey[]) => void;
  showHistory: boolean;
  onShowHistoryChange: (value: boolean) => void;
  hiddenHistoryCount: number;
  onReset: () => void;
}

/** 模型相关页面共用的一套筛选栏，保证评估页与模型管理页的交互一致。 */
export function ModelFilterToolbar({
  repositoryOptions,
  repositoryValue,
  onRepositoryChange,
  repositoryLabel = "所属仓库",
  repositoryDisabled = false,
  algorithmCategory,
  onAlgorithmCategoryChange,
  featureSetFilter,
  onFeatureSetFilterChange,
  sourceFilter,
  onSourceFilterChange,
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
        {repositoryOptions && onRepositoryChange && (
          <div className="model-filter-control model-filter-repository">
            <span className="filter-label">{repositoryLabel}</span>
            <Select
              value={repositoryValue}
              onChange={onRepositoryChange}
              disabled={repositoryDisabled}
              options={repositoryOptions}
              popupMatchSelectWidth={false}
              aria-label="按仓库筛选模型"
            />
          </div>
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
              { value: "kamei14", label: "仅专家" },
              { value: "kamei14+semantic", label: "专家 + 语义" },
            ]}
          />
        </div>
        <div className="model-filter-control">
          <span className="filter-label">模型来源</span>
          <Segmented
            size="small"
            value={sourceFilter}
            onChange={(value) => onSourceFilterChange(value as ModelSourceFilter)}
            options={[
              { value: "all", label: "全部" },
              { value: "repository", label: "仓库模型" },
              { value: "global", label: "全局兜底" },
              { value: "public_dataset", label: "公开数据集" },
            ]}
          />
        </div>
      </div>

      <div className="model-filter-row model-filter-row-secondary">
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
