/** API-04：查询提交详情与风险解释。契约见《产品设计文档》2.6。 */

import { apiGet } from "./client";
import type { CommitDetail, CommitDiff, LocalizationResponse } from "./types";

/** 查询单次提交的详情（14 维特征、缺陷概率、风险因素）。 */
export function fetchCommitDetail(commitHash: string): Promise<CommitDetail> {
  return apiGet<CommitDetail>(`/commits/${encodeURIComponent(commitHash)}`);
}

/** 查询提交的可疑代码行定位（API-09）；按需调用，避免拖慢详情首屏。 */
export function fetchLocalization(
  commitHash: string,
  repositoryId?: number,
): Promise<LocalizationResponse> {
  const suffix = repositoryId === undefined ? "" : `?repository_id=${repositoryId}`;
  return apiGet<LocalizationResponse>(
    `/commits/${encodeURIComponent(commitHash)}/localization${suffix}`,
  );
}

/** 查询某文件在提交中的 diff；文件不在变更内时 available=false。 */
export function fetchCommitDiff(
  commitHash: string,
  file: string,
  repositoryId?: number,
): Promise<CommitDiff> {
  const params = new URLSearchParams({ file });
  if (repositoryId !== undefined) params.set("repository_id", String(repositoryId));
  return apiGet<CommitDiff>(
    `/commits/${encodeURIComponent(commitHash)}/diff?${params.toString()}`,
  );
}
