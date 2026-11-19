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
  return filename.replace(/\.csv$/i, "") || "上传数据集";
}

/**
 * 上传公开数据集（原来只收两列的 CSV 上传，现在自动识别列名）。
 *
 * 提交标识、标签、提交时间与 14 维特征列都由后端自动识别，因此 Kamei 这类
 * 「一个项目一份 CSV」的原始文件可以直接拖进来；带齐特征与时间的样本可以直接训练。
 */
interface CsvUploadCardProps {
  /** 上传成功后通知外部刷新数据集清单。 */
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
      setError(`文件超过 ${MAX_BYTES / (1024 * 1024)} MB 上限，请拆分后再上传`);
      return;
    }
    setUploading(true);
    setError(null);
    try {
      setResult(await uploadDatasetCsv(file, name.trim() || defaultDatasetName(file.name)));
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
      title="上传公开数据集"
      description="拖入任意项目的原始 CSV，程序自动识别提交标识、缺陷标签、提交时间与 14 维特征；带特征的样本可以直接训练。"
      extra={<span className="panel-kicker">API-07</span>}
    >
      <div className="upload-strip">
        <label className="file-picker" htmlFor="csv-file">
          <span className="file-picker-title">选择 CSV 文件</span>
          <span className="file-picker-hint">CSV · 最大 100 MB</span>
          <input
            id="csv-file"
            aria-label="选择 CSV 文件"
            type="file"
            accept=".csv,text/csv"
            onChange={(event) => chooseFile(event.target.files?.[0] ?? null)}
          />
          {file && (
            <span className="file-picker-selected">
              {file.name} · {formatBytes(file.size)}
            </span>
          )}
        </label>

        <label className="ui-field upload-strip-name">
          <span className="ui-field-label">数据集名称</span>
          <Input
            id="csv-name"
            value={name}
            placeholder="上传后用于识别这份数据集"
            onChange={(event) => setName(event.target.value)}
            disabled={!file || uploading}
          />
        </label>

        <div className="upload-strip-actions">
          <Button
            type="primary"
            loading={uploading}
            disabled={!file || uploading}
            onClick={() => void handleUpload()}
          >
            上传并校验
          </Button>
          {file && !uploading && <Button onClick={() => chooseFile(null)}>清除文件</Button>}
        </div>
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
            <span>
              可训练 <strong>{result.quality.trainable ?? 0}</strong>
            </span>
          </div>
        </div>
      )}
    </SectionCard>
  );
}
