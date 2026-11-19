import { Alert, Button, Descriptions } from "antd";
import { useEffect, useState } from "react";

import { asApiError } from "../api/client";
import {
  fetchAvailableDatasets,
  importDataset,
} from "../api/datasets";
import type { AvailableDataset, ImportedDataset } from "../api/types";
import { SectionCard } from "./console/SectionCard";

/** 把后端错误码翻译成用户能照着做的提示。 */
const ERROR_HINTS: Record<string, string> = {
  DATASET_ALREADY_IMPORTED: "该数据集已经导入过，直接复用既有记录即可。",
  DATASET_NOT_FOUND: "后端未注册该数据集标识，请确认 key 是否正确。",
  DATASET_QUALITY_CHECK_FAILED:
    "数据集质量校验未通过：请确认文件已放到 datasets/ 目录，且包含 commit_hash、is_buggy 两列。",
};

/**
 * 公开数据集导入卡片（API-07 前端化）。
 *
 * 导入成功后展示来源、标签口径、样本数与质量结论；导入失败按错误码给出可操作提示。
 */
interface DatasetImportCardProps {
  /** 导入成功后通知页面刷新数据集列表。 */
  onImported?: () => void;
}

export function DatasetImportCard({ onImported }: DatasetImportCardProps = {}) {
  const [datasetKey, setDatasetKey] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<ImportedDataset | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [available, setAvailable] = useState<AvailableDataset[] | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchAvailableDatasets()
      .then((list) => {
        if (cancelled) return;
        // 只展示文件已就绪或已经导入的数据集；未放置文件的注册项
        // 点了只会报错，属于无效选项。
        const ready = list.items.filter(
          (item) => item.file_exists || item.imported,
        );
        setAvailable(ready);
        setDatasetKey((current) =>
          current && ready.some((item) => item.key === current)
            ? current
            : (ready[0]?.key ?? null),
        );
      })
      .catch(() => {
        // 查询失败时按“没有可用项”处理，避免一直停在检查中。
        if (!cancelled) setAvailable([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const handleImport = async () => {
    if (datasetKey === null) return;
    setSubmitting(true);
    setError(null);
    try {
      const imported = await importDataset({ dataset_key: datasetKey });
      setResult(imported);
      onImported?.();
    } catch (cause) {
      const apiError = asApiError(cause);
      setError(ERROR_HINTS[String(apiError.code)] ?? apiError.message);
    } finally {
      setSubmitting(false);
    }
  };

  const options =
    available?.map((item) => ({
      key: item.key,
      label: item.name,
      hint: item.label_scheme,
    })) ?? [];
  const selectedOption = options.find((item) => item.key === datasetKey);
  const selectedAvailability = available?.find((item) => item.key === datasetKey);
  const fileMissing = selectedAvailability ? !selectedAvailability.file_exists : true;
  const alreadyImported = selectedAvailability?.imported ?? false;

  return (
    <SectionCard
      title="公开数据集"
      description="导入已有的公开缺陷数据集，登记来源、标签口径与质量结论。"
      extra={<span className="panel-kicker">API-07</span>}
      bodyClassName="dataset-import-body"
    >
      {available === null ? (
        <p className="muted">正在检查可导入的公开数据集…</p>
      ) : options.length === 0 ? (
        <Alert
          type="info"
          showIcon
          message="没有可直接导入的公开数据集"
          description="请先把数据文件放到仓库根目录 datasets/ 下，或直接使用 CSV/Excel 上传。"
        />
      ) : (
      <div className="dataset-option-list" role="listbox" aria-label="公开数据集">
        {options.map((item) => {
          const state = available?.find((entry) => entry.key === item.key);
          return (
            <button
              type="button"
              key={item.key}
              role="option"
              aria-selected={datasetKey === item.key}
              className={`dataset-option${datasetKey === item.key ? " is-selected" : ""}`}
              onClick={() => setDatasetKey(item.key)}
            >
              <span className="dataset-option-main">
                <strong>{item.label}</strong>
                <span>{item.hint}</span>
              </span>
              <span className="dataset-option-side">
                {state && (
                  <span
                    className={`dataset-option-status${
                      state.imported
                        ? " is-imported"
                        : state.file_exists
                          ? " is-ready"
                          : " is-missing"
                    }`}
                  >
                    {state.imported ? "已导入" : state.file_exists ? "文件就绪" : "未放置文件"}
                  </span>
                )}
                <code>{item.key}</code>
              </span>
            </button>
          );
        })}
      </div>
      )}

      {error && <Alert style={{ marginTop: 16 }} type="error" showIcon message={error} />}

      <Alert
        style={{ marginTop: 16 }}
        type="info"
        showIcon
        message="公开数据集的口径差异"
        description="标签通常只有「有/无缺陷」，且以 Java 项目为主；导入后会落库并给出质量明细，用于跨仓库基准训练。"
      />

      {result && (
        <>
          <Descriptions
            style={{ marginTop: 16 }}
            size="small"
            column={2}
            bordered
            items={[
              { key: "name", label: "数据集", children: result.name },
              { key: "key", label: "标识", children: result.dataset_key },
              { key: "source", label: "来源", children: result.source_url ?? "—" },
              { key: "label", label: "标签口径", children: result.label_scheme ?? "—" },
              { key: "count", label: "有效样本", children: result.sample_count },
              {
                key: "rows",
                label: "原始行数",
                children: result.quality?.rows ?? result.rows_total ?? "—",
              },
              {
                key: "invalid",
                label: "无效行",
                children: result.quality?.invalid ?? result.rows_invalid ?? "—",
              },
              {
                key: "duplicates",
                label: "重复行",
                children: result.quality?.duplicates ?? result.rows_duplicate ?? "—",
              },
              {
                key: "positives",
                label: "正例数",
                children: result.quality?.positives ?? result.positives ?? "—",
              },
              { key: "quality", label: "质量结论", children: result.quality_note },
              { key: "at", label: "导入时间", children: result.imported_at },
            ]}
          />
        </>
      )}

      <div className="dataset-import-actions">
        <Button
          type="primary"
          loading={submitting}
          disabled={datasetKey === null || fileMissing || alreadyImported}
          onClick={() => void handleImport()}
        >
          导入数据集
        </Button>
        <span className="ui-field-hint">
          {alreadyImported
            ? "该数据集已导入，可在下方「数据集资产」中查看样本与质量明细。"
            : fileMissing
              ? `请把 ${selectedAvailability?.file_name ?? "数据集 CSV"} 放到仓库根目录 datasets/ 下，或改用右侧 CSV 上传。`
              : selectedOption
                ? `当前选择：${selectedOption.label}；导入后样本会落库，可浏览并用于基准训练。`
                : "导入后样本会落库。"}
        </span>
      </div>
    </SectionCard>
  );
}
