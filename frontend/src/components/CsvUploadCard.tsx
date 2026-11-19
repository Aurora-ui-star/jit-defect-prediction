import { Alert, Button, Input } from "antd";
import { useState } from "react";

import { asApiError } from "../api/client";
import { uploadDatasetCsv } from "../api/datasets";
import type { DatasetUploadResult } from "../api/datasets";
import { SectionCard } from "./console/SectionCard";

const MAX_BYTES = 100 * 1024 * 1024;

function formatBytes(value: number): string {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

function defaultDatasetName(filename: string): string {
  return filename.replace(/\.(csv|xlsx)$/i, "") || "上传数据集";
}

/**
 * CSV 样本上传（B5）。
 *
 * 上传两列：commit_hash 与 is_defect_introducing，支持 CSV / XLSX。后端返回质量报告，
 * 页面立即展示源文件、大小、有效/无效/重复与正例数，不需要刷新。
 */
interface CsvUploadCardProps {
  /** 上传成功后通知页面刷新数据集列表。 */
  onUploaded?: () => void;
}

export function CsvUploadCard({ onUploaded }: CsvUploadCardProps = {}) {
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [result, setResult] = useState<DatasetUploadResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  const chooseFile = (next: File | null) => {
    setError(null);
    setResult(null);
    setFile(next);
    setName(next ? defaultDatasetName(next.name) : "");
  };

  const handleUpload = async () => {
    if (!file) {
      setError("请先选择 CSV 文件");
      return;
    }
    if (file.size > MAX_BYTES) {
      setError("文件超过 100 MB 上限，请拆分后再上传");
      return;
    }
    setUploading(true);
    setError(null);
    try {
      const format = file.name.toLowerCase().endsWith(".xlsx") ? "xlsx" : "csv";
      setResult(
        await uploadDatasetCsv(
          file,
          name.trim() || defaultDatasetName(file.name),
          undefined,
          format,
        ),
      );
      onUploaded?.();
    } catch (cause) {
      const apiError = asApiError(cause);
      setError(
        apiError.code === "DATASET_UPLOAD_INVALID" ||
          apiError.code === "DATASET_QUALITY_CHECK_FAILED"
          ? apiError.message
          : `上传失败：${apiError.message}`,
      );
    } finally {
      setUploading(false);
    }
  };

  return (
    <SectionCard
      title="样本文件上传"
      description="支持 CSV / Excel：commit_hash、is_defect_introducing 两列；空标签会保留为“未标注”。"
      extra={<span className="panel-kicker">B5</span>}
      className="csv-upload-card"
    >
      <div className="csv-upload-grid">
        <label className="file-picker" htmlFor="csv-file">
          <span className="file-picker-title">选择 CSV 文件</span>
          <span className="file-picker-hint">CSV / XLSX · 最大 100 MB</span>
          <input
            id="csv-file"
            aria-label="选择 CSV 文件"
            type="file"
            accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            onChange={(event) => chooseFile(event.target.files?.[0] ?? null)}
          />
          {file && (
            <span className="file-picker-selected">
              {file.name} · {formatBytes(file.size)}
            </span>
          )}
        </label>

        <div className="ui-field">
          <label className="ui-field-label" htmlFor="csv-name">
            数据集名称
          </label>
          <Input
            id="csv-name"
            value={name}
            placeholder="上传后用于识别这批样本"
            onChange={(event) => setName(event.target.value)}
            disabled={!file || uploading}
          />
          <span className="ui-field-hint">默认使用文件名；可改成更容易识别的名称。</span>
          <div className="csv-upload-checklist">
            <span>上传时会自动校验</span>
            <ul>
              <li>提交哈希必须是 7~40 位十六进制字符</li>
              <li>重复提交只保留第一条，并计入质量结论</li>
              <li>标签支持 1/0、true/false、yes/no</li>
            </ul>
          </div>
        </div>
      </div>

      <div className="ui-actions-row csv-upload-actions">
        <Button
          type="primary"
          loading={uploading}
          disabled={!file || uploading}
          onClick={() => void handleUpload()}
        >
          上传并校验
        </Button>
        {file && !uploading && (
          <Button onClick={() => chooseFile(null)}>清除文件</Button>
        )}
      </div>

      {error && <Alert type="error" showIcon message={error} style={{ marginTop: 14 }} />}

      {result && (
        <div className="upload-result" role="status">
          <div className="upload-result-head">
            <strong>{result.dataset.name}</strong>
            <span>{result.dataset.sample_count} 条有效样本</span>
          </div>
          <div className="upload-result-grid">
            <span>
              总行数 <strong>{result.quality.rows}</strong>
            </span>
            <span>
              有效 <strong>{result.quality.valid}</strong>
            </span>
            <span>
              无效 <strong>{result.quality.invalid}</strong>
            </span>
            <span>
              重复 <strong>{result.quality.duplicates}</strong>
            </span>
            <span>
              正例 <strong>{result.quality.positives}</strong>
            </span>
          </div>
          <p className="muted">{result.quality.quality_note}</p>
        </div>
      )}
    </SectionCard>
  );
}
