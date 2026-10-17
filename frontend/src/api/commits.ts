/** API-04：查询提交详情与风险解释。契约见《产品设计文档》2.6。 */

import { apiGet } from "./client";
import type { CommitDetail } from "./types";

/** 查询单次提交的详情（14 维特征、缺陷概率、风险因素）。 */
export function fetchCommitDetail(commitHash: string): Promise<CommitDetail> {
  return apiGet<CommitDetail>(`/commits/${encodeURIComponent(commitHash)}`);
}
