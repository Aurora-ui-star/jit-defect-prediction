import { App as AntApp, Button, Empty, Popconfirm, Table, Tag } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useState } from "react";

import { asApiError } from "../api/client";
import {
  deleteDataset,
  fetchDatasetSamples,
  fetchDatasets,
} from "../api/datasets";
import type { DatasetSampleItem, DatasetSummary } from "../api/datasets";
import { CsvUploadCard } from "./CsvUploadCard";
import { FEATURE_SCROLL_WIDTH, featureColumns } from "./FeatureColumns";
import { HelpTip } from "./HelpTip";
import { formatAuthor, formatDateTime } from "../utils/format";
import { TablePagination } from "./TablePagination";
import { SectionCard } from "./console/SectionCard";
import { goTo } from "../state/consoleState";

/**
 * 公开数据集管理：导入、列表、样本浏览与删除。
 *
 * 与「数据集」页分开：这里只管理脱离仓库的公开数据集资产。
 */
export function PublicDatasetManager() {
  const { message } = AntApp.useApp();
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState<DatasetSummary | null>(null);
  const [samples, setSamples] = useState<DatasetSampleItem[]>([]);
  const [sampleTotal, setSampleTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(10);
  const [samplesLoading, setSamplesLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const result = await fetchDatasets();
      setDatasets(result.items);
      setSelected((current) =>
        current && result.items.some((item) => item.id === current.id)
          ? current
          : null,
      );
    } catch (cause) {
      message.error(`读取数据集失败：${asApiError(cause).message}`);
    } finally {
      setLoading(false);
    }
  }, [message]);

  useEffect(() => {
    void load();
  }, [load]);

  const loadSamples = useCallback(
    async (datasetId: number, nextPage: number, nextSize: number) => {
      setSamplesLoading(true);
      try {
        const result = await fetchDatasetSamples(datasetId, nextPage, nextSize);
        setSamples(result.items);
        setSampleTotal(result.total);
        setPage(result.page);
        setSize(result.size);
      } catch (cause) {
        message.error(`读取样本失败：${asApiError(cause).message}`);
      } finally {
        setSamplesLoading(false);
      }
    },
    [message],
  );

  useEffect(() => {
    if (selected === null) {
      setSamples([]);
      setSampleTotal(0);
      return;
    }
    void loadSamples(selected.id, 1, size);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected?.id]);

  const handleDelete = async (dataset: DatasetSummary) => {
    try {
      await deleteDataset(dataset.id);
      message.success("数据集已删除");
      await load();
    } catch (cause) {
      message.error(`删除失败：${asApiError(cause).message}`);
    }
  };

  const columns: ColumnsType<DatasetSummary> = [
    {
      title: "数据集",
      dataIndex: "name",
      render: (_: unknown, row) => (
        <div className="cell-stack">
          <span className="cell-stack-main">{row.name}</span>
          <span className="cell-stack-sub">{row.dataset_key}</span>
        </div>
      ),
    },
    {
      title: (
        <span className="feature-col-head">
          样本数
          <HelpTip title="样本数是什么">
            <p>CSV 里通过检查、真正入库的条数。</p>
            <p>它可能小于文件总行数。格式不对的行和重复的提交标识都会被剔除。</p>
          </HelpTip>
        </span>
      ),
      dataIndex: "sample_count",
      width: 110,
      align: "center",
    },
    {
      title: (
        <span className="feature-col-head">
          质量结论
          <HelpTip title="这行文字是怎么来的">
            <p>上传时逐行检查得到的结果，记录总行数、有效行数、无效行数、重复行数与正例占比。</p>
            <p>行数对不上时，先看这里的第一条问题描述，它会带原始行号。</p>
          </HelpTip>
        </span>
      ),
      dataIndex: "quality_note",
      ellipsis: true,
      render: (value: string | null) => value ?? "—",
    },
    {
      title: "导入时间",
      dataIndex: "imported_at",
      width: 180,
      align: "center",
      render: (value: string) => value.replace("T", " ").slice(0, 16),
    },
    {
      title: "操作",
      key: "actions",
      width: 240,
      align: "center",
      render: (_: unknown, row) => (
        <div className="row-actions">
          <Button type="link" onClick={() => setSelected(row)}>
            查看样本
          </Button>
          <Button type="link" onClick={() => goTo({ view: "training" })}>
            去训练
          </Button>
          <Popconfirm
            title="删除数据集？"
            description="只删除登记记录，不影响已训练的模型。"
            okText="删除"
            cancelText="取消"
            okButtonProps={{ danger: true }}
            onConfirm={() => void handleDelete(row)}
          >
            <Button type="link" danger>
              删除
            </Button>
          </Popconfirm>
        </div>
      ),
    },
  ];

  /**
   * 样本预览列：提交信息 + 作者/时间 + 14 维特征。
   *
   * 公开数据集与仓库样本走同一套特征列，保证「同一列在两处含义一致」；
   * 作者与时间在后端补齐前显示「—」，不会因为缺字段把整列藏起来。
   */
  const sampleColumns: ColumnsType<DatasetSampleItem> = [
    {
      title: "提交",
      dataIndex: "commit_hash",
      width: 110,
      fixed: "left",
      render: (hash: string) => <code className="mono">{hash.slice(0, 10)}</code>,
    },
    {
      title: "作者",
      dataIndex: "author",
      width: 110,
      render: (value: string | null | undefined) => formatAuthor(value ?? null),
    },
    {
      title: "提交时间",
      dataIndex: "committed_at",
      width: 150,
      align: "center",
      render: (value: string | null | undefined) =>
        value ? formatDateTime(value) : "—",
    },
    {
      title: "缺陷标签",
      dataIndex: "is_defect_introducing",
      width: 96,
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
    ...featureColumns<DatasetSampleItem>(),
  ];

  return (
    <>
      <CsvUploadCard onUploaded={() => void load()} />

      <SectionCard title="已导入数据集">
        <Table
          rowKey="id"
          size="middle"
          loading={loading}
          columns={columns}
          dataSource={datasets}
          pagination={false}
          locale={{ emptyText: <Empty description="还没有导入公开数据集" /> }}
        />
      </SectionCard>

      {selected && (
        <SectionCard title={`样本预览 · ${selected.name}`}>
          <Table
            rowKey="commit_hash"
            size="small"
            loading={samplesLoading}
            columns={sampleColumns}
            dataSource={samples}
            pagination={false}
            scroll={{ x: FEATURE_SCROLL_WIDTH }}
            locale={{ emptyText: "该数据集没有样本" }}
          />
          <TablePagination
            page={page}
            size={size}
            total={sampleTotal}
            disabled={samplesLoading}
            onChangePage={(next) => void loadSamples(selected.id, next, size)}
            onChangeSize={(next) => void loadSamples(selected.id, 1, next)}
          />
        </SectionCard>
      )}
    </>
  );
}

