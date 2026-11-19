import {
  Alert,
  App as AntApp,
  Button,
  Checkbox,
  Empty,
  Select,
  Table,
  Tag,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useMemo, useState } from "react";

import { asApiError } from "../api/client";
import {
  exportDatasetSamples,
  fetchDatasetFeatureDistribution,
  fetchDatasetLabelStats,
  fetchDatasets,
  fetchDatasetSamples,
  fetchDatasetStats,
} from "../api/datasets";
import type { DatasetSampleItem, DatasetSummary } from "../api/datasets";
import type {
  FeatureDistribution,
  LabelStats,
  SampleStats,
} from "../api/samples";
import { TablePagination } from "./TablePagination";
import { LabelRateChart } from "./charts/LabelRateChart";
import { DistributionCompare } from "./charts/DistributionCompare";
import { SectionCard } from "./console/SectionCard";
import { formatDateTime } from "../utils/format";
import { FEATURE_META } from "../utils/features";
import { sanitizeFilename, saveBlob } from "../utils/download";

interface PublicDatasetViewProps {
  /** 导入成功后递增，触发数据集清单刷新。 */
  refreshKey?: number;
}

function formatRate(rate: number | null): string {
  return rate === null ? "—" : `${(rate * 100).toFixed(1)}%`;
}

function featureLabel(key: string): string {
  const meta = FEATURE_META.find(
    (item) => item.key === key || item.short.toLowerCase() === key.toLowerCase(),
  );
  return meta ? `${meta.short} · ${meta.name}` : key;
}

function StatTile({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="stat-tile ui-kpi">
      <span className="stat-tile-label ui-kpi-label">{label}</span>
      <strong className="stat-tile-value ui-kpi-value">{value}</strong>
      {hint && <span className="stat-tile-hint ui-kpi-hint">{hint}</span>}
    </div>
  );
}

/**
 * 公开数据集视图：与仓库模式对齐的统计、样本浏览、按年正例率与特征分布。
 *
 * 数据集在导入阶段已完成去重与无效行剔除，因此不提供「清洗前后对比」。
 */
export function PublicDatasetView({ refreshKey = 0 }: PublicDatasetViewProps) {
  const { message } = AntApp.useApp();
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [datasetId, setDatasetId] = useState<number | null>(null);
  const [stats, setStats] = useState<SampleStats | null>(null);
  const [labelStats, setLabelStats] = useState<LabelStats | null>(null);
  const [samples, setSamples] = useState<DatasetSampleItem[]>([]);
  const [sampleTotal, setSampleTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [labeledOnly, setLabeledOnly] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [feature, setFeature] = useState<string>("");
  const [distribution, setDistribution] = useState<FeatureDistribution | null>(null);
  const [distributionLoading, setDistributionLoading] = useState(false);
  const [exporting, setExporting] = useState(false);

  const loadDatasets = useCallback(async () => {
    try {
      const result = await fetchDatasets();
      const items = result.items ?? [];
      setDatasets(items);
      setDatasetId((current) =>
        current !== null && items.some((item) => item.id === current)
          ? current
          : (items[0]?.id ?? null),
      );
    } catch (cause) {
      setError(asApiError(cause).message);
    }
  }, []);

  useEffect(() => {
    void loadDatasets();
  }, [loadDatasets, refreshKey]);

  useEffect(() => {
    if (datasetId === null) {
      setStats(null);
      setLabelStats(null);
      setSamples([]);
      setSampleTotal(0);
      setDistribution(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    Promise.all([
      fetchDatasetStats(datasetId),
      fetchDatasetLabelStats(datasetId),
      fetchDatasetSamples(datasetId, 1, pageSize, labeledOnly),
    ])
      .then(([nextStats, nextLabels, nextSamples]) => {
        if (cancelled) return;
        setStats(nextStats);
        setLabelStats(nextLabels);
        setSamples(nextSamples.items);
        setSampleTotal(nextSamples.total);
        setPage(1);
      })
      .catch((cause) => {
        if (!cancelled) setError(asApiError(cause).message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [datasetId, labeledOnly, pageSize]);

  const reloadSamples = useCallback(
    async (nextPage: number, nextSize: number) => {
      if (datasetId === null) return;
      setLoading(true);
      try {
        const result = await fetchDatasetSamples(
          datasetId,
          nextPage,
          nextSize,
          labeledOnly,
        );
        setSamples(result.items);
        setSampleTotal(result.total);
        setPage(result.page);
        setPageSize(result.size);
      } catch (cause) {
        setError(asApiError(cause).message);
      } finally {
        setLoading(false);
      }
    },
    [datasetId, labeledOnly],
  );

  const featureOptions = useMemo(() => {
    const keys = new Set<string>();
    for (const sample of samples) {
      for (const key of Object.keys(sample.features ?? {})) keys.add(key);
    }
    if (keys.size === 0) {
      for (const meta of FEATURE_META) keys.add(meta.key);
    }
    return [...keys].map((key) => ({ value: key, label: featureLabel(key) }));
  }, [samples]);

  useEffect(() => {
    if (feature && featureOptions.some((item) => item.value === feature)) return;
    setFeature(featureOptions[0]?.value ?? "");
  }, [feature, featureOptions]);

  useEffect(() => {
    if (datasetId === null || !feature) {
      setDistribution(null);
      return;
    }
    let cancelled = false;
    setDistributionLoading(true);
    fetchDatasetFeatureDistribution(datasetId, feature)
      .then((result) => {
        if (!cancelled) setDistribution(result);
      })
      .catch(() => {
        if (!cancelled) setDistribution(null);
      })
      .finally(() => {
        if (!cancelled) setDistributionLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [datasetId, feature]);

  const handleExport = async () => {
    if (datasetId === null) return;
    setExporting(true);
    try {
      const result = await exportDatasetSamples(datasetId);
      saveBlob(result.blob, sanitizeFilename(result.filename));
      message.success(
        result.rowCount === null
          ? "数据集已开始下载"
          : `已导出 ${result.rowCount} 条样本`,
      );
    } catch (cause) {
      message.error(`导出失败：${asApiError(cause).message}`);
    } finally {
      setExporting(false);
    }
  };

  const columns: ColumnsType<DatasetSampleItem> = [
    {
      title: "提交",
      dataIndex: "commit_hash",
      render: (hash: string) => <code className="mono">{hash.slice(0, 10)}</code>,
    },
    {
      title: "提交时间",
      dataIndex: "committed_at",
      width: 190,
      align: "center",
      render: (value: string | null) => (value ? formatDateTime(value) : <span className="muted">—</span>),
    },
    {
      title: "缺陷标签",
      dataIndex: "label",
      width: 110,
      align: "center",
      render: (value: boolean | null) =>
        value === null ? (
          <Tag>未标注</Tag>
        ) : value ? (
          <Tag color="red">缺陷</Tag>
        ) : (
          <Tag color="green">无缺陷</Tag>
        ),
    },
    {
      title: "特征数",
      key: "features",
      width: 100,
      align: "center",
      render: (_: unknown, row) => Object.keys(row.features ?? {}).length || "—",
    },
  ];

  if (datasets.length === 0) {
    return (
      <SectionCard title="数据集分析" description="导入或上传数据集后，这里会展示统计与样本。">
        <Empty description="还没有已导入的数据集" />
      </SectionCard>
    );
  }

  return (
    <>
      <SectionCard
        title="数据集分析"
        description="选择已导入的数据集，查看样本、标签分布与特征分布。"
        extra={<span className="panel-kicker">与仓库样本同级</span>}
      >
        <div className="dataset-analysis-toolbar">
          <Select
            aria-label="选择数据集"
            style={{ minWidth: 280 }}
            value={datasetId ?? undefined}
            onChange={(value) => setDatasetId(value)}
            options={datasets.map((dataset) => ({
              value: dataset.id,
              label: `${dataset.name} · ${dataset.sample_count.toLocaleString()} 条`,
            }))}
          />
          <Checkbox
            checked={labeledOnly}
            onChange={(event) => setLabeledOnly(event.target.checked)}
          >
            只看已标注
          </Checkbox>
          <Button
            className="soft-button"
            loading={exporting}
            disabled={datasetId === null}
            onClick={() => void handleExport()}
          >
            导出样本 CSV
          </Button>
        </div>

        {error && <Alert type="error" showIcon message={error} style={{ marginTop: 12 }} />}

        <div className="stat-row" style={{ marginTop: 16 }}>
          <StatTile label="样本总数" value={stats ? String(stats.total) : "—"} hint="该数据集已入库样本" />
          <StatTile label="已标注" value={stats ? String(stats.labeled) : "—"} hint="有缺陷标签的样本" />
          <StatTile label="缺陷样本" value={stats ? String(stats.defects) : "—"} hint="label = 1" />
          <StatTile
            label="正例率"
            value={stats ? formatRate(stats.positive_rate) : "—"}
            hint={stats && stats.labeled === 0 ? "尚无已标注样本" : "缺陷数 / 已标注数"}
          />
        </div>
      </SectionCard>

      <SectionCard title="样本浏览" extra={<span className="panel-kicker">数据集</span>}>
        <Table
          size="small"
          rowKey="commit_hash"
          loading={loading}
          columns={columns}
          dataSource={samples}
          pagination={false}
          locale={{ emptyText: "该数据集还没有样本" }}
          expandable={{
            expandedRowRender: (row) => (
              <div className="feature-detail">
                <table className="feature-detail-table">
                  <thead>
                    <tr>
                      <th>特征</th>
                      <th>取值</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(row.features ?? {}).map(([key, value]) => (
                      <tr key={key}>
                        <td>{featureLabel(key)}</td>
                        <td>{String(value)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ),
          }}
        />
        <TablePagination
          page={page}
          size={pageSize}
          total={sampleTotal}
          disabled={loading}
          onChangePage={(next) => void reloadSamples(next, pageSize)}
          onChangeSize={(next) => void reloadSamples(1, next)}
        />
      </SectionCard>

      <SectionCard title="按年正例率" extra={<span className="panel-kicker">数据集</span>}>
        {labelStats ? (
          <LabelRateChart buckets={labelStats.buckets} />
        ) : (
          <p className="muted">正在读取按年统计…</p>
        )}
      </SectionCard>

      <SectionCard title="特征分布" extra={<span className="panel-kicker">数据集</span>}>
        <div className="dataset-analysis-toolbar">
          <Select
            aria-label="特征分布"
            style={{ minWidth: 260 }}
            value={feature || undefined}
            onChange={setFeature}
            options={featureOptions}
          />
          {distributionLoading && <span className="muted">正在计算分布…</span>}
        </div>
        <DistributionCompare
          feature={feature}
          before={distribution}
          after={null}
          afterReason="数据集在导入时已完成去重与无效行剔除，不提供清洗前后对比。"
        />
      </SectionCard>
    </>
  );
}
