/** API-01 / API-02 / 仓库移除：仓库接入、仓库列表与删除。契约见《产品设计文档》2.3、2.4。 */

import { apiDelete, apiGet, apiPost } from "./client";
import type {
  CreateRepositoryRequest,
  Repository,
  RepositoryPage,
  RepositoryRemoval,
} from "./types";

/** 仓库列表默认每页条数，与后端分页约定一致。 */
export const REPO_PAGE_SIZE = 20;

/** 创建仓库分析任务（API-01）。 */
export function createRepository(payload: CreateRepositoryRequest): Promise<Repository> {
  return apiPost<Repository>("/repositories", payload);
}

/**
 * 查询仓库列表（API-02）。
 *
 * 仓库管理页靠轮询本接口刷新各仓库的解析进度——设计文档的接口清单里没有
 * 「查询单个仓库」的接口，因此按列表刷新。
 */
export function fetchRepositories(page = 1, size = REPO_PAGE_SIZE): Promise<RepositoryPage> {
  const params = new URLSearchParams({ page: String(page), size: String(size) });
  return apiGet<RepositoryPage>(`/repositories?${params.toString()}`);
}

/**
 * 删除仓库及其全部派生数据（提交、特征、预测）。
 *
 * **不可逆**，调用前必须让用户二次确认。
 * 分析中的仓库后端会返回 `REPO_ALREADY_ANALYZING`（409），需单独提示。
 */
export function deleteRepository(repositoryId: number): Promise<RepositoryRemoval> {
  return apiDelete<RepositoryRemoval>(`/repositories/${repositoryId}`);
}
