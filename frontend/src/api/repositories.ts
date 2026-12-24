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

/** 保存全局缺陷阈值（0~1）；后端会把阈值写入所有仓库并重算全部既有预测结论。 */
export function updateThreshold(
  repositoryId: number,
  payload: { threshold: number },
): Promise<{
  repository_id: number;
  threshold: number;
  repositories: number;
  regraded: number;
}> {
  return apiPut(`/repositories/${repositoryId}/threshold`, payload);
}

/**
 * 保存账号级缺陷阈值（U27）：没有仓库时也能保存，新建首个仓库时自动继承。
 * 账号已有仓库时效果与 `updateThreshold` 相同——写入全部仓库并重算存量预测。
 */
export function saveAccountThreshold(payload: { threshold: number }): Promise<{
  threshold: number;
  repositories: number;
  regraded: number;
}> {
  return apiPut(`/me/threshold`, payload);
}

export function deleteRepository(
  repositoryId: number,
): Promise<{ deleted: number; deleted_models: number[] }> {
  return apiDelete<{ deleted: number; deleted_models: number[] }>(
    `/repositories/${repositoryId}`,
  );
}

/**
 * 取消（停止）正在进行的分析任务。
 *
 * 契约（PR #89 已实现）：
 * - `POST /repositories/{id}/cancel`，无请求体；
 * - 返回 `{ repository_id, status, kept_commits }`：
 *   `status` 为 `CANCELED`，`kept_commits` 是停下时已经入库的提交数。
 * - 已是终态时幂等返回当前状态，不报错。
 *
 * 语义上要区分两件事，不能混：
 * - **暂停**：任务让出 worker，之后可以接着跑。需要断点续跑能力。
 * - **停止**：任务作废，已经入库的数据保留（不要回滚，否则白跑），
 *   下次「同步」从头开始或按增量补齐。
 *
 * 后端选择「停止 + 保留已入库数据」，因为断点续跑的粒度依赖解析器
 * 内部状态，短期做不到；而「保留已完成的部分」对用户已经够用。
 */
export const REPOSITORY_CANCEL_READY = true;

export interface CancelRepositoryResult {
  repository_id: number;
  status: string;
  /** 停下时已经入库的提交数；这些数据会保留 */
  kept_commits: number;
}

export function cancelRepository(
  repositoryId: number,
): Promise<CancelRepositoryResult> {
  return apiPost<CancelRepositoryResult>(`/repositories/${repositoryId}/cancel`, {});
}
