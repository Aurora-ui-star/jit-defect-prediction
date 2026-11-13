/** API-01 / API-02：仓库接入与仓库列表。契约见《产品设计文档》2.3、2.4。 */

import { apiDelete, apiGet, apiPost, apiPut } from "./client";
import type {
  CreateRepositoryRequest,
  Repository,
  RepositoryPage,
} from "./types";

/** 仓库列表默认每页条数，与后端分页约定一致。 */
export const REPO_PAGE_SIZE = 20;

/** 创建仓库分析任务（API-01）。 */
export function createRepository(
  payload: CreateRepositoryRequest,
): Promise<Repository> {
  return apiPost<Repository>("/repositories", payload);
}

/**
 * 查询仓库列表（API-02）。
 *
 * 仓库管理页靠轮询本接口刷新各仓库的解析进度——设计文档的接口清单里没有
 * 「查询单个仓库」的接口，因此按列表刷新。
 */
export function fetchRepositories(
  page = 1,
  size = REPO_PAGE_SIZE,
): Promise<RepositoryPage> {
  const params = new URLSearchParams({
    page: String(page),
    size: String(size),
  });
  return apiGet<RepositoryPage>(`/repositories?${params.toString()}`);
}

/** 删除仓库及其提交、特征、预测和模型产物。 */
/** 查询单个仓库详情（含当前风险阈值）。 */
export function fetchRepository(repositoryId: number): Promise<Repository> {
  return apiGet<Repository>(`/repositories/${repositoryId}`);
}

/** 保存仓库的缺陷阈值（0~1）；后端会按新阈值重算既有预测结论。 */
export function updateThreshold(
  repositoryId: number,
  payload: { threshold: number },
): Promise<{
  repository_id: number;
  threshold: number;
  regraded: number;
  /** 按新阈值重算了指标的分类模型数 */
  metrics_recomputed: number;
}> {
  return apiPut(`/repositories/${repositoryId}/threshold`, payload);
}

export function deleteRepository(
  repositoryId: number,
): Promise<{ deleted: number; deleted_models: number[] }> {
  return apiDelete<{ deleted: number; deleted_models: number[] }>(
    `/repositories/${repositoryId}`,
  );
}
