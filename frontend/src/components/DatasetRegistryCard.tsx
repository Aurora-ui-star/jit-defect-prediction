import {
  Alert,
  App as AntApp,
  Button,
  Empty,
  Popconfirm,
  Select,
  Table,
  Tag,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useRef, useState } from "react";

import { asApiError } from "../api/client";
import {
  deleteDataset,
  fetchDatasetMatch,
  fetchDatasetSamples,
  fetchDatasets,
} from "../api/datasets";
import type { DatasetSummary } from "../api/datasets";
import type { DatasetMatch, DatasetSampleItem, DatasetSamplesPage } from "../api/types";
import { setConsoleState } from "../state/consoleState";
import { useRepositories } from "../state/repositories";
import { FEATURE_META, formatFeatureValue } from "../utils/features";
import { formatDateTime } from "../utils/format";
import { formatRepositoryLabel } from "../utils/repositoryLabel";
import { SectionCard } from "./console/SectionCard";
import { StatTile } from "./console/StatTile";
import { StateHint } from "./StateHint";

interface DatasetRegistryCardProps {
  /** 当前选中的仓库；用于计算数据集与仓库的提交匹配度。 */
  repositoryId: number | null;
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
 * 并提前告诉用户「有多少提交能匹配当前仓库」，避免误以为导入即可训练。
 */
export function DatasetRegistryCard({
  repositoryId,
  refreshKey = 0,
}: DatasetRegistryCardProps) {
  const { message } = AntApp.useApp();
  const { items: repositories } = useRepositories();
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [samples, setSamples] = useState<DatasetSamplesPage | null>(null);
  const [samplesLoading, setSamplesLoading] = useState(false);
  const [match, setMatch] = useState<DatasetMatch | null>(null);
  const [matchRepositoryId, setMatchRepositoryId] = useState<number | null>(
    repositoryId,
  );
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
    setMatchRepositoryId(repositoryId);
  }, [repositoryId]);

  useEffect(() => {
    if (selectedId !== null) {
      detailRef.current?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    }
  }, [selectedId]);

  useEffect(() => {
    if (selectedId === null) {
      setSamples(null);
      setMatch(null);
      return;
    }
    let cancelled = false;
    setSamplesLoading(true);
    Promise.all([
      fetchDatasetSamples(selectedId, page, 10),
      matchRepositoryId === null
        ? Promise.resolve<DatasetMatch | null>(null)
        : fetchDatasetMatch(selectedId, matchRepositoryId),
    ])
      .then(([samplePage, matchResult]) => {
        if (cancelled) return;
        setSamples(samplePage);
        setMatch(matchResult);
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
  }, [selectedId, page, matchRepositoryId]);

  const handleDelete = async (datasetId: number) => {
    try {
      await deleteDataset(datasetId);
      message.success("数据集已删除，样本同时清理");
      if (selectedId === datasetId) {
        setSelectedId(null);
        setSamples(null);
        setMatch(null);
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

            <div className="dataset-match-filter">
              <span className="filter-label">仓库匹配（可选）</span>
              <Select
                allowClear
                aria-label="仓库匹配"
                style={{ minWidth: 260 }}
                placeholder="不检查仓库匹配"
                value={matchRepositoryId ?? undefined}
                onChange={(value) => setMatchRepositoryId(value ?? null)}
                options={repositories.map((repo) => ({
                  value: repo.id,
                  label: formatRepositoryLabel(repo),
                }))}
              />
              <span className="muted">
                只用于检查数据集有多少提交能匹配该仓库，不影响基准训练。
              </span>
            </div>

            {matchRepositoryId === null ? (
              <Alert
                type="info"
                showIcon
                message="基准训练不依赖仓库；如需检查数据集能否作为某个仓库的标签来源，可在上方选择仓库。"
              />
            ) : match && match.matched === 0 ? (
              <Alert
                type="warning"
                showIcon
                message="与当前仓库没有可匹配的提交"
                description="公开数据集通常来自其他项目，不能直接训练当前仓库；但可以使用数据集自带的 14 维特征做下方基准训练。"
              />
            ) : (
              match && (
                <Alert
                  type="success"
                  showIcon
                  message={`可匹配 ${match.matched} / ${match.total} 条提交（其中正例 ${match.matched_positives} 条）`}
                  description="匹配上的样本可以在训练页作为标签来源；未匹配样本会被跳过。"
                />
              )
            )}

            <div className="dataset-benchmark-cta">
              <div>
                <h4>训练基准模型</h4>
                <p>
                  已迁移到模型训练页：选择「公开数据集」后可以使用本项目、模型与预处理配置。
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
                onChange: setPage,
              }}
            />
          </div>
        )}
    </SectionCard>
  );
}
