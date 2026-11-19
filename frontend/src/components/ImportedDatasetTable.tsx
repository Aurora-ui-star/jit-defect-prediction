import { Table, Tag } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useCallback, useEffect, useState } from "react";

import { fetchDatasets } from "../api/datasets";
import type { DatasetSummary } from "../api/datasets";
import { SectionCard } from "./console/SectionCard";

interface ImportedDatasetTableProps {
  /** 导入成功后递增，触发重新拉取。 */
  refreshKey?: number;
}

/** 已登记数据集清单：导入或上传后用于确认结果。 */
export function ImportedDatasetTable({ refreshKey = 0 }: ImportedDatasetTableProps) {
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const result = await fetchDatasets();
      setDatasets(result.items);
    } catch {
      setDatasets([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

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
      title: "样本数",
      dataIndex: "sample_count",
      width: 96,
      align: "center",
    },
    {
      title: "质量结论",
      dataIndex: "quality_note",
      ellipsis: true,
      render: (value: string | null) => value ?? "—",
    },
    {
      title: "来源",
      dataIndex: "source_url",
      width: 220,
      ellipsis: true,
      render: (value: string | null) =>
        value ? <Tag>{value.replace(/^https?:\/\//, "")}</Tag> : <span className="muted">—</span>,
    },
    {
      title: "导入时间",
      dataIndex: "imported_at",
      width: 170,
      align: "center",
      render: (value: string) => value.replace("T", " ").slice(0, 16),
    },
  ];

  return (
    <SectionCard
      title="已导入数据集"
      description="导入或上传成功后会出现在这里，训练页可直接选用。"
      extra={<span className="panel-kicker">资产</span>}
    >
      <Table
        size="small"
        rowKey="id"
        loading={loading}
        columns={columns}
        dataSource={datasets}
        pagination={false}
        locale={{ emptyText: "还没有已登记的数据集" }}
      />
    </SectionCard>
  );
}
