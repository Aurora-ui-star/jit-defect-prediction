import type { Repository } from "../api/types";
import { formatDateTime } from "../utils/format";
import {
  REPO_STATUS_CLASS,
  REPO_STATUS_LABELS,
  isPendingStatus,
} from "../utils/repositories";

interface RepositoryTableProps {
  items: Repository[];
  /** 点击「查看风险提交」时回调；仅对已完成的仓库可用 */
  onOpenRiskList: (repositoryId: number) => void;
}

/** 仓库列表，展示解析状态并作为进入风险列表的入口。 */
export function RepositoryTable({ items, onOpenRiskList }: RepositoryTableProps) {
  return (
    <table className="table">
      <thead>
        <tr>
          <th className="repo-id">ID</th>
          <th>仓库地址</th>
          <th className="num">已解析提交</th>
          <th>状态</th>
          <th>接入时间</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        {items.map((repo) => {
          const pending = isPendingStatus(repo.status);
          return (
            <tr key={repo.id}>
              <td className="repo-id">{repo.id}</td>
              <td className="repo-url-cell">
                {repo.url}
                {repo.default_branch && <span className="repo-branch">{repo.default_branch}</span>}
              </td>
              <td className="num commits-cell" title={`提交数上限 ${repo.max_commits}`}>
                {repo.commits}
                <span className="repo-limit"> / {repo.max_commits}</span>
              </td>
              <td>
                <span className={`tag ${REPO_STATUS_CLASS[repo.status]}`}>
                  {REPO_STATUS_LABELS[repo.status]}
                </span>
              </td>
              <td className="time-cell">{formatDateTime(repo.created_at)}</td>
              <td>
                <button
                  type="button"
                  disabled={repo.status !== "DONE"}
                  title={pending ? "解析尚未完成" : undefined}
                  onClick={() => onOpenRiskList(repo.id)}
                >
                  查看风险提交
                </button>
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
