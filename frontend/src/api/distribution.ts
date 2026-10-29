/** API-07：按模块的风险分布（任务 7.10 的消费方，前端 8.7）。 */

import { apiGet } from "./client";
import type { ModuleDistributionResponse } from "./types";

/**
 * 查询某仓库各模块的提交总数与高风险占比。
 *
 * 仓库不存在 → `REPOSITORY_NOT_FOUND`；无生效模型 → `PREDICTION_NOT_READY`；
 * 有仓库但尚无模块数据时返回空 `modules`，不算错误（旧数据未回填 `commit.modules`，
 * 重新分析仓库后才有值）。
 */
export function fetchModuleDistribution(
  repositoryId: number,
): Promise<ModuleDistributionResponse> {
  return apiGet<ModuleDistributionResponse>(
    `/repositories/${repositoryId}/risk-distribution`,
  );
}
