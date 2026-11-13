import { Select } from "antd";
import { useCallback, useMemo, useState } from "react";

import { fetchCommitDiff } from "../api/commits";
import type { CommitDiffLine, LocalizationResponse } from "../api/types";
import { DEMO_COMMIT_DIFF } from "../demo/mockConsoleData";
import { useAsyncResource } from "../hooks/useAsyncResource";
import { DataState } from "./console/DataState";

interface SourceDiffViewerProps {
  commitHash: string;
  repositoryId?: number;
  localization: LocalizationResponse | null;
  demo?: boolean;
}

function suspiciousLevels(
  localization: LocalizationResponse | null,
): Map<string, string> {
  const result = new Map<string, string>();
  for (const line of localization?.lines ?? []) {
    result.set(`${line.file}:${line.line}`, line.level);
  }
  return result;
}

function lineClass(line: CommitDiffLine, level: string | undefined): string {
  const classes = ["source-line"];
  if (line.type === "add") classes.push("is-add");
  if (line.type === "del") classes.push("is-del");
  if (level) classes.push("is-suspicious", `level-${level}`);
  return classes.join(" ");
}

/**
 * 按文件展示提交 diff，并把定位结果映射回源码行。
 *
 * 文件列表来自 localization 的可疑行；没有定位结果时不猜测文件，直接提示用户
 * 先执行定位。这样源码高亮与“为什么高亮”始终有同一份证据链。
 */
export function SourceDiffViewer({
  commitHash,
  repositoryId,
  localization,
  demo = false,
}: SourceDiffViewerProps) {
  const files = useMemo(
    () => [...new Set((localization?.lines ?? []).map((line) => line.file))],
    [localization],
  );
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const currentFile = selectedFile && files.includes(selectedFile) ? selectedFile : files[0] ?? null;
  const levels = useMemo(() => suspiciousLevels(localization), [localization]);

  const loadDiff = useCallback(() => {
    if (!currentFile) return Promise.reject(new Error("未选择文件"));
    if (demo) return Promise.resolve(DEMO_COMMIT_DIFF);
    return fetchCommitDiff(commitHash, currentFile, repositoryId);
  }, [commitHash, currentFile, demo, repositoryId]);

  const resource = useAsyncResource(loadDiff, [currentFile], {
    enabled: currentFile !== null,
  });

  if (files.length === 0) {
    return (
      <DataState
        compact
        kind="blocked"
        title="先定位可疑行"
        message="源码视图需要定位结果提供的文件列表。请先点击「查看可疑代码行」。"
      />
    );
  }

  if (resource.loading) {
    return <DataState compact kind="loading" message="正在读取源码 diff…" />;
  }

  if (resource.error) {
    return (
      <DataState
        compact
        kind="error"
        title="源码加载失败"
        message={resource.error.message}
        action={
          <button type="button" className="ant-btn ant-btn-link" onClick={() => void resource.reload()}>
            重试
          </button>
        }
      />
    );
  }

  if (!resource.data?.available) {
    return (
      <DataState
        compact
        kind="blocked"
        title="没有可展示的 diff"
        message={resource.data?.reason ?? "该提交没有源码变更记录，请重新分析仓库后重试。"}
      />
    );
  }

  return (
    <div className="source-view">
      <div className="source-view-head">
        <Select
          aria-label="源码文件"
          value={currentFile ?? undefined}
          style={{ minWidth: 260, maxWidth: "100%" }}
          onChange={setSelectedFile}
          options={files.map((file) => ({ value: file, label: file }))}
        />
        <span className="source-view-file">
          {resource.data.lines.length} 行 · {files.length} 个文件
        </span>
      </div>
      <div className="source-code" role="region" aria-label="源码变更">
        {resource.data.lines.map((line) => {
          const level = levels.get(`${currentFile}:${line.line}`);
          return (
            <div className={lineClass(line, level)} key={`${line.line}-${line.type}`}>
              <span className="source-line-no">{line.line}</span>
              <span className="source-line-content">{line.content || " "}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
