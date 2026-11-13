import { Alert } from "antd";

import { fetchSzzTrace } from "../api/samples";
import { DEMO_SZZ_TRACE } from "../demo/mockConsoleData";
import { DataState } from "./console/DataState";
import { useAsyncResource } from "../hooks/useAsyncResource";
import { formatAuthor, formatDateTime } from "../utils/format";

interface SzzTracePanelProps {
  commitHash: string;
  repositoryId?: number;
  demo?: boolean;
}

/** 提交详情中的 SZZ 标注来源：修复提交 → 引入提交的链路。 */
export function SzzTracePanel({ commitHash, repositoryId, demo = false }: SzzTracePanelProps) {
  const resource = useAsyncResource(
    () => (demo ? Promise.resolve(DEMO_SZZ_TRACE) : fetchSzzTrace(commitHash, repositoryId)),
    [commitHash, repositoryId, demo],
  );

  if (resource.loading) {
    return <DataState kind="loading" compact message="正在读取标注溯源…" />;
  }
  if (resource.error) {
    return (
      <Alert
        type="error"
        showIcon
        message="SZZ 溯源加载失败"
        description={resource.error.message}
        action={
          <button type="button" className="ant-btn ant-btn-link" onClick={() => void resource.reload()}>
            重试
          </button>
        }
      />
    );
  }

  const trace = resource.data;
  if (!trace || !trace.labeled || trace.fix_commits.length === 0) {
    return (
      <DataState
        compact
        kind="empty"
        title="没有可用的 SZZ 链路"
        message={
          trace && !trace.labeled
            ? "该提交尚未标注，不能回溯到修复提交。"
            : "该提交没有被判定为引入缺陷，或历史数据中没有可用的修复提交。"
        }
      />
    );
  }

  return (
    <div className="szz-panel">
      <p className="szz-head">
        缺陷类型：<strong>{trace.defect_type ?? "未分类"}</strong>
        <span className="muted">（由 {trace.fix_commits.length} 个修复提交回溯得到）</span>
      </p>
      <ol className="szz-chain">
        {trace.fix_commits.map((commit) => (
          <li className="szz-node" key={commit.commit_hash}>
            <span className="szz-node-kicker">修复提交</span>
            <code className="mono">{commit.commit_hash.slice(0, 10)}</code>
            <span className="muted">
              {formatAuthor(commit.author)} · {formatDateTime(commit.committed_at)} · 改动{" "}
              {commit.changed_lines} 行
            </span>
          </li>
        ))}
      </ol>
    </div>
  );
}
