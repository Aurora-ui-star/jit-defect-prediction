import {
  Alert,
  App as AntApp,
  Button,
  Empty,
  Popconfirm,
  Table,
  Tag,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useRef, useState } from "react";

import { asApiError } from "../api/client";
import {
  deleteDataset,
  fetchDatasetSamples,
  fetchDatasets,
} from "../api/datasets";
import type { DatasetSummary } from "../api/datasets";
import type { DatasetSampleItem, DatasetSamplesPage } from "../api/types";
import { setConsoleState } from "../state/consoleState";
import { FEATURE_META, formatFeatureValue } from "../utils/features";
import { formatDateTime } from "../utils/format";
import { SectionCard } from "./console/SectionCard";
import { StatTile } from "./console/StatTile";
import { StateHint } from "./StateHint";

interface DatasetRegistryCardProps {
  /** 外部导入成功后递增，触发列表刷新。 */
  refreshKey?: number;
}

function positiveRate(dataset: DatasetSummary): string {
  if (!dataset.sample_count) return "—";
  return `${((dataset.positives / dataset.sample_count) * 100).toFixed(1)}%`;
}

/**
 * 已导入数据集的资产视图。
 *
 * 公开数据集导入后会落库样本；这里负责浏览样本、看标签/缺陷类型分布，
 * 并引导用户去训练页做基准训练。
 */
export function DatasetRegistryCard({ refreshKey = 0 }: DatasetRegistryCardProps) {
  const { message } = AntApp.useApp();
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [samples, setSamples] = useState<DatasetSamplesPage | null>(null);
  const [samplesLoading, setSamplesLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const detailRef = useRef<HTMLDivElement>(null);

  const loadDatasets = useCallback(async () => {
    setLoading(true);
    try {
      const result = await fetchDatasets();
      setDatasets(result.items);
      setSelectedId((current) =>
        current !== null && result.items.some((dataset) => dataset.id === current)
          ? current
          : null,
      );
      setError(null);
    } catch (cause) {
      setError(asApiError(cause).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDatasets();
  }, [loadDatasets, refreshKey]);

  useEffect(() => {
    if (selectedId !== null) {
      detailRef.current?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    }
  }, [selectedId]);

  useEffect(() => {
    if (selectedId === null) {
      setSamples(null);
      return;
    }
    let cancelled = false;
    setSamplesLoading(true);
    fetchDatasetSamples(selectedId, page, 10)
      .then((samplePage) => {
        if (cancelled) return;
        setSamples(samplePage);
      })
      .catch((cause) => {
        if (!cancelled) setError(asApiError(cause).message);
      })
      .finally(() => {
        if (!cancelled) setSamplesLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId, page]);

  const handleDelete = async (datasetId: number) => {
    try {
      await deleteDataset(datasetId);
      message.success("数据集已删除，样本同时清理");
      if (selectedId === datasetId) {
        setSelectedId(null);
        setSamples(null);
      }
      await loadDatasets();
    } catch (cause) {
      message.error(`删除失败：${asApiError(cause).message}`);
    }
  };

  const columns: ColumnsType<DatasetSummary> = [
    {
      title: "数据集",
      dataIndex: "name",
      width: 190,
      render: (_, dataset) => (
        <div className="dataset-registry-name">
          <strong>{dataset.name}</strong>
          <code>{dataset.dataset_key}</code>
        </div>
      ),
    },
    {
      title: "来源",
      dataIndex: "source_url",
      width: 150,
      ellipsis: true,
      className: "dataset-source-column",
      render: (value: string | null) => value ?? "—",
    },
    {
      title: "样本",
      dataIndex: "sample_count",
      width: 90,
      render: (value: number) => value.toLocaleString(),
    },
    {
      title: "正例率",
      key: "positive_rate",
      width: 80,
      render: (_, dataset) => positiveRate(dataset),
    },
    {
      title: "质量",
      key: "quality",
      width: 170,
      render: (_, dataset) => (
        <span className="dataset-registry-quality">
          原始 {dataset.rows_total} · 无效 {dataset.rows_invalid}
          <br />
          重复 {dataset.rows_duplicate}
        </span>
      ),
    },
    {
      title: "导入时间",
      dataIndex: "imported_at",
      width: 120,
      render: (value: string) => formatDateTime(value),
    },
    {
      title: "操作",
      key: "actions",
      width: 150,
      render: (_, dataset) => (
        <div className="dataset-registry-actions">
          <Button
            size="small"
            onClick={() => {
              setPage(1);
              setSelectedId(dataset.id);
            }}
          >
            查看样本
          </Button>
          <Popconfirm
            title="删除这个数据集？"
            description="已落库的样本会一并删除，训练记录不受影响。"
            okText="删除"
            cancelText="取消"
            onConfirm={() => void handleDelete(dataset.id)}
          >
            <Button size="small" danger type="text">
              删除
            </Button>
          </Popconfirm>
        </div>
      ),
    },
  ];

  const sampleColumns: ColumnsType<DatasetSampleItem> = [
    {
      title: "项目",
      dataIndex: "source_project",
      width: 110,
      render: (value: string | null) => value ?? "—",
    },
    {
      title: "提交标识",
      dataIndex: "commit_hash",
      ellipsis: true,
      render: (value: string) => <code>{value}</code>,
    },
    {
      title: "提交时间",
      dataIndex: "committed_at",
      width: 160,
      render: (value: string | null) => (value ? formatDateTime(value) : "—"),
    },
    {
      title: "标签",
      dataIndex: "is_defect_introducing",
      width: 110,
      render: (value: boolean | null) =>
        value === null ? (
          <Tag>未标注</Tag>
        ) : value ? (
          <Tag color="red">引入缺陷</Tag>
        ) : (
          <Tag color="green">未引入</Tag>
        ),
    },
    {
      title: "缺陷类型",
      dataIndex: "defect_type",
      width: 140,
      render: (value: string | null) => value ?? "—",
    },
  ];

  const selected = datasets.find((dataset) => dataset.id === selectedId) ?? null;
  const selectedStats = samples?.stats ?? null;

  return (
    <SectionCard
      title="数据集资产"
      description="导入后的公开数据集会落库样本：可查看标签与缺陷类型分布，并评估能否用于当前仓库的训练。"
      extra={<span className="panel-kicker">② 缺陷数据收集</span>}
    >
      {error && <Alert type="error" showIcon message={error} style={{ marginBottom: 16 }} />}

      {loading && datasets.length === 0 ? (
        <StateHint kind="loading" message="正在读取数据集…" />
      ) : datasets.length === 0 ? (
        <Empty description="还没有导入或上传任何数据集。" />
      ) : (
        <>
          <Table<DatasetSummary>
            rowKey="id"
            size="small"
            loading={loading}
            dataSource={datasets}
            columns={columns}
            pagination={false}
            tableLayout="fixed"
            scroll={{ x: 950 }}
            rowClassName={(dataset) =>
              dataset.id === selectedId ? "dataset-registry-row is-selected" : "dataset-registry-row"
            }
          />

        </>
      )}

      {selected && (
        <div className="dataset-registry-detail" ref={detailRef}>
          <div className="dataset-registry-detail-head">
            <div>
              <h3>样本预览 · {selected.name}</h3>
              <p>{selected.quality_note ?? "暂无质量结论"}</p>
            </div>
            <div className="dataset-registry-detail-actions">
              <Tag color="blue">已落库 {selected.sample_count.toLocaleString()} 条</Tag>
              <Button size="small" type="text" onClick={() => setSelectedId(null)}>
                收起
              </Button>
            </div>
          </div>

            {selectedStats && (
              <>
                <div className="stat-row">
                  <StatTile label="样本总数" value={String(selectedStats.total)} />
                  <StatTile label="已标注" value={String(selectedStats.labeled)} />
                  <StatTile label="正例" value={String(selectedStats.positives)} />
                  <StatTile
                    label="缺陷类型"
                    value={String(Object.keys(selectedStats.defect_types).length)}
                  />
                </div>
                {Object.keys(selectedStats.projects ?? {}).length > 0 && (
                  <div className="dataset-project-row">
                    {Object.entries(selectedStats.projects ?? {}).map(([project, stat]) => (
                      <Tag key={project}>
                        {project} · {stat.total.toLocaleString()} 条 · 正例{" "}
                        {stat.total
                          ? `${((stat.positives / stat.total) * 100).toFixed(1)}%`
                          : "—"}
                      </Tag>
                    ))}
                  </div>
                )}
              </>
            )}

            <div className="dataset-benchmark-cta">
              <div>
                <h4>训练基准模型</h4>
                <p>
                  公开数据集用于跨仓库基准训练；如需给当前仓库补标签，请使用 SZZ 或上传带真实
                  Git commit 的数据集。
                </p>
              </div>
              <Button
                type="primary"
                onClick={() =>
                  setConsoleState({ view: "training", dataset: selected.id })
                }
              >
                去模型训练
              </Button>
            </div>

            <Table<DatasetSampleItem>
              rowKey="commit_hash"
              size="small"
              loading={samplesLoading}
              dataSource={samples?.items ?? []}
              columns={sampleColumns}
              scroll={{ x: 760 }}
              expandable={{
                rowExpandable: (sample) => Boolean(sample.features),
                expandedRowRender: (sample) => (
                  <div className="dataset-feature-grid">
                    {FEATURE_META.map((meta) => (
                      <div key={meta.key} className="dataset-feature-item">
                        <span>{meta.short}</span>
                        <strong>{formatFeatureValue(sample.features?.[meta.key], meta.kind)}</strong>
                      </div>
                    ))}
                  </div>
                ),
              }}
              pagination={{
                current: page,
                pageSize: 10,
                total: samples?.total ?? 0,
                showSizeChanger: false,
                showQuickJumper: true,
                onChange: setPage,
              }}
            />
          </div>
        )}
    </SectionCard>
  );
}
