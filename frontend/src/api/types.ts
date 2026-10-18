/** 在线接口的数据契约，字段与《产品设计文档》2.5 / 2.6 节保持一致。 */

import type { RiskLevel } from "../utils/risk";

/** API-03 列表中的单条提交风险。 */
export interface RiskPredictionItem {
  commit_hash: string;
  author: string | null;
  /** ISO 8601 提交时间 */
  committed_at: string;
  /** 缺陷概率，0~1 */
  risk_probability: number;
  risk_level: RiskLevel;
}

/** API-03 的分页响应数据。 */
export interface RiskPredictionPage {
  /** 当前筛选条件下的总条数（非当前页条数） */
  total: number;
  page: number;
  size: number;
  /** 产出这批预测的模型，列表需展示当前生效模型标识 */
  model_run_id: number;
  items: RiskPredictionItem[];
}

/** 列表排序方式：按缺陷概率降序（默认）或按提交时间降序。 */
export type RiskSort = "risk_desc" | "time_desc";

/** API-03 的查询参数。 */
export interface RiskListQuery {
  sort?: RiskSort;
  risk_level?: RiskLevel;
  page?: number;
  size?: number;
}

/** 离线分析任务状态，取值与后端 `TaskStatus` 一致。 */
export type RepoStatus = "QUEUED" | "RUNNING" | "DONE" | "FAILED";

/** 仓库实体，字段与 `repository` 表一致。 */
export interface Repository {
  id: number;
  url: string;
  default_branch: string | null;
  max_commits: number;
  status: RepoStatus;
  /** 该仓库已解析入库的提交数（由 API-02 附带返回，非 repository 表字段） */
  commits: number;
  /** 该仓库被评为高风险的提交数（由 API-02 附带返回，非 repository 表字段） */
  high_risk_commits: number;
  created_at: string;
  last_analyzed_at: string | null;
}

/** API-02 的分页响应数据。 */
export interface RepositoryPage {
  total: number;
  page: number;
  size: number;
  items: Repository[];
}

/** API-01 的请求体。 */
export interface CreateRepositoryRequest {
  url: string;
  /** 省略时由后端使用默认值 2000 */
  max_commits?: number;
}

/** API-04 中的单条风险因素（由后端把 top_factors 的 JSON 转为带说明的列表）。 */
export interface RiskFactor {
  /** 特征名称，如「NF 修改文件数」 */
  feature: string;
  /** 该特征在本次提交上的取值 */
  value: number | string | boolean;
  /** 贡献度，数值越大影响越大 */
  contribution: number;
  /** 自然语言说明 */
  description: string;
}

/**
 * API-04 的响应数据。
 *
 * `features` 为「特征字段名 → 取值」的映射。按设计文档正文应含 Kamei 14 维，
 * 但示例只列了 3 项，故此处按部分返回处理，渲染时按 14 维标准顺序补齐。
 */
export interface CommitDetail {
  commit_hash: string;
  risk_probability: number;
  risk_level: RiskLevel;
  features: Record<string, number | string | boolean | null>;
  top_factors: RiskFactor[];
}
