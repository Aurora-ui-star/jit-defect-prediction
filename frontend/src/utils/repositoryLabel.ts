import type { Repository } from "../api/types";

/** 从 Git URL 提取用户可读的 owner/name；不展示协议和域名。 */
export function repositoryName(url: string): string {
  return (
    url
      .replace(/^git@[^:]+:/, "")
      .replace(/^https?:\/\/[^/]+\//, "")
      .replace(/\.git$/, "")
      .replace(/\/$/, "") || url
  );
}

/**
 * 仓库统一展示格式：#序号 仓库名。
 *
 * 序号来自后端独立字段 `sequence_no`，不拿数据库主键冒充；字段缺失时退化为
 * 仓库名，绝不把内部 id 显示给用户。
 */
export function formatRepositoryLabel(
  repository: Pick<Repository, "url" | "sequence_no">,
): string {
  const name = repositoryName(repository.url);
  return repository.sequence_no === null || repository.sequence_no === undefined
    ? name
    : `#${repository.sequence_no} ${name}`;
}

/** 在已加载的仓库列表中按内部 id 找稳定展示标签；找不到时只显示 id。 */
export function formatRepositoryLabelById(
  repositoryId: number | null | undefined,
  repositories: Pick<Repository, "id" | "url" | "sequence_no">[],
): string {
  if (repositoryId === null || repositoryId === undefined) return "全局兜底";
  const repository = repositories.find((item) => item.id === repositoryId);
  return repository ? formatRepositoryLabel(repository) : "仓库（编号缺失）";
}
