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
