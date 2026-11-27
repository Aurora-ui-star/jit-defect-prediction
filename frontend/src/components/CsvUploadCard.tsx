import { Alert, Button, Input, Table, Tag } from "antd";
import type { ColumnsType } from "antd/es/table";
import { useState } from "react";

import { asApiError } from "../api/client";
import { uploadDatasetCsv } from "../api/datasets";
import type { DatasetUploadResult } from "../api/datasets";
import { SectionCard } from "./console/SectionCard";
import { HelpTip } from "./HelpTip";
import { PREVIEW_MAX_ROWS, previewLocalCsv } from "../utils/csvPreview";
import type { CsvPreview } from "../utils/csvPreview";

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
 * 上传公开数据集。
 *
 * 两段式：**选完文件先在本地解析出表格给用户看**，确认列名与数据形态没问题，
 * 再点上传。之前只有「上传并校验」一个按钮，用户传完只能看到「有效 N 条」，
 * 列是不是对、标签列有没有被漏掉全凭猜。
 *
 * 按钮文案去掉了「校验」二字：对用户来说这是一次上传动作，
 * 逐行检查是上传过程中顺带做的，没必要写进按钮里（检查项见标题旁的问号）。
 */
interface CsvUploadCardProps {
  /** 上传成功后通知外部刷新列表。 */
  onUploaded?: () => void;
}

export function CsvUploadCard({ onUploaded }: CsvUploadCardProps = {}) {
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [preview, setPreview] = useState<CsvPreview | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [result, setResult] = useState<DatasetUploadResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  const chooseFile = async (next: File | null) => {
    setError(null);
    setResult(null);
    setPreview(null);
    setPreviewError(null);
    setFile(next);
    setName(next ? defaultDatasetName(next.name) : "");
    if (!next) return;
    try {
      setPreview(await previewLocalCsv(next));
    } catch (cause) {
      setPreviewError(cause instanceof Error ? cause.message : "无法预览这个文件");
    }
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

  /**
   * 预览表列：完全按 CSV 自己的表头生成，不做任何重命名。
   * 用户就是靠「表头长得对不对」判断文件有没有选错，替它翻译反而看不出来。
   */
  const previewColumns: ColumnsType<{ key: number; cells: string[] }> =
    (preview?.headers ?? []).map((header, index) => ({
      title: header || `第 ${index + 1} 列`,
      key: String(index),
      width: 150,
      ellipsis: true,
      render: (_: unknown, row) => row.cells[index] ?? "",
    }));

  const previewRows = (preview?.rows ?? []).map((cells, index) => ({
    key: index,
    cells,
  }));

  return (
    <SectionCard
      title={
        <span className="label-with-tip">
          <span>上传公开数据集</span>
          <HelpTip title="上传时会做哪些检查">
            <p>上传后系统会逐行读一遍，做三件事：</p>
            <ul>
              <li>
                <strong>识别列</strong>：找出提交标识、缺陷标签、提交时间与 14 维特征列；
              </li>
              <li>
                <strong>剔掉无效行</strong>：提交标识格式不对、标签无法识别的行不入库；
              </li>
              <li>
                <strong>去重</strong>：同一个提交标识只保留第一条。
              </li>
            </ul>
            <p>
              不合要求的行会被跳过并写明原因，整份文件通常不会因此失败。只有一行都不可用的时候才会报错。
            </p>
          </HelpTip>
        </span>
      }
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
            onChange={(event) => {
              void chooseFile(event.target.files?.[0] ?? null);
            }}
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
            上传
          </Button>
          {file && !uploading && <Button onClick={() => void chooseFile(null)}>清除文件</Button>}
        </div>
      </div>

      {previewError && (
        <Alert
          type="warning"
          showIcon
          message={`无法预览：${previewError}`}
          style={{ marginTop: 12 }}
        />
      )}

      {/* 选完文件立刻把表格摊出来：列名、前几行数据、总共多少行 */}
      {preview && preview.headers.length > 0 && (
        <div className="csv-preview">
          <div className="csv-preview-head">
            <strong>文件内容预览</strong>
            <span className="muted">
              共 {preview.headers.length} 列
              {preview.truncated
                ? ` · 仅展示前 ${PREVIEW_MAX_ROWS} 行`
                : ` · 共 ${preview.scannedRows} 行`}
            </span>
          </div>
          <Table
            size="small"
            rowKey="key"
            columns={previewColumns}
            dataSource={previewRows}
            pagination={false}
            scroll={{ x: Math.max(600, preview.headers.length * 150), y: 320 }}
            locale={{ emptyText: "文件里没有数据行" }}
          />
        </div>
      )}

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
          {result.quality.invalid > 0 && (
            <p className="muted" style={{ marginTop: 8 }}>
              <Tag color="orange">提示</Tag>
              有 {result.quality.invalid} 行没有入库，原因见下方数据集的「质量结论」。
            </p>
          )}
        </div>
      )}
    </SectionCard>
  );
}
