import { Alert, Button, Descriptions } from "antd";
import { useState } from "react";

import { asApiError } from "../api/client";
import { DATASET_OPTIONS, importDataset } from "../api/datasets";
import type { ImportedDataset } from "../api/types";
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
export function DatasetImportCard() {
  const [datasetKey, setDatasetKey] = useState<string>(DATASET_OPTIONS[0].key);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<ImportedDataset | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleImport = async () => {
    setSubmitting(true);
    setError(null);
    try {
      const imported = await importDataset({ dataset_key: datasetKey });
      setResult(imported);
    } catch (cause) {
      const apiError = asApiError(cause);
      setError(ERROR_HINTS[String(apiError.code)] ?? apiError.message);
    } finally {
      setSubmitting(false);
    }
  };

  const selectedOption = DATASET_OPTIONS.find((item) => item.key === datasetKey);

  return (
    <SectionCard
      title="公开数据集"
      description="导入已有的公开缺陷数据集，登记来源、标签口径与质量结论。"
      extra={<span className="panel-kicker">API-07</span>}
    >
      <div className="dataset-option-list" role="listbox" aria-label="公开数据集">
        {DATASET_OPTIONS.map((item) => (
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
            <code>{item.key}</code>
          </button>
        ))}
      </div>

      <div className="dataset-import-actions">
        <Button type="primary" loading={submitting} onClick={() => void handleImport()}>
          导入数据集
        </Button>
        <span className="ui-field-hint">
          {selectedOption ? `当前选择：${selectedOption.label}；原始 CSV 不入库。` : "原始 CSV 不入库。"}
        </span>
      </div>

      {error && <Alert style={{ marginTop: 16 }} type="error" showIcon message={error} />}

      {result && (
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
            { key: "count", label: "样本数", children: result.sample_count },
            { key: "quality", label: "质量结论", children: result.quality_note },
            { key: "at", label: "导入时间", children: result.imported_at },
          ]}
        />
      )}
    </SectionCard>
  );
}
