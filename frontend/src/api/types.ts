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
  /**
   * 所属模块，可传多个（趋势图「按模块的风险分布」下钻、以及筛选控件多选）。
   *
   * 精确匹配很重要：`org.eclipse.jgit` 与 `org.eclipse.jgit.test` 是两个不同模块。
   * **多个取值是并集**：多勾一个模块应该看到更多，不是更少。
   */
  module?: string[];
  /**
   * 时间桶标识，可传多个，如 `["2026-05", "2026-06"]`。
   *
   * **不要在前端把桶标识换算成日期**：边界由后端 `period_bounds` 统一计算，
   * 与趋势图同一套规则。前端各算一遍，一旦对「周从周几开始」理解不同，
   * 就会出现「图上说这月 30 条、点进去 28 条」。
   */
  period?: string[];
  /** 与 `period` 搭配的粒度；不传时后端按月处理。 */
  granularity?: TrendGranularity;
  page?: number;
  size?: number;
}

/** 离线分析任务状态，取值与后端 `TaskStatus` 一致。 */
export type RepoStatus = "QUEUED" | "RUNNING" | "DONE" | "FAILED";

/** 分析过程中可被观测到的阶段（与后端 AnalysisStage 一致）。 */
export type AnalysisStage = "CLONE" | "PARSE";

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
  /** 当前阶段；只在 status 为 RUNNING 时有值，终态为 null */
  stage: AnalysisStage | null;
  /** 当前阶段已完成的数量 */
  progress_done: number;
  /** 当前阶段的总量；克隆阶段尚不知道总提交数，为 null */
  progress_total: number | null;
  /** 0~100 的百分比；总量未知时为 null（前端据此显示不确定进度条） */
  progress_percent: number | null;
  /** 进度心跳时间；用「多久没更新」判断是否卡住 */
  progress_updated_at: string | null;
}

/** API-02 的分页响应数据。 */
export interface RepositoryPage {
  total: number;
  page: number;
  size: number;
  items: Repository[];
}

/** 仓库移除操作实际删掉的各类记录数。 */
export interface RepositoryRemovalCounts {
  commits: number;
  feature_vectors: number;
  predictions: number;
}

/**
 * 移除仓库的结果。
 *
 * `removed` 逐类给出被删行数，前端据此提示「已移除 N 条提交、M 条预测」——
 * 只说「删除成功」会让用户无从核对到底删掉了什么。
 */
export interface RepositoryRemoval {
  repository_id: number;
  url: string;
  removed: RepositoryRemovalCounts;
  /** 本地克隆目录是否一并清理；false 表示本就没有或清理失败（不影响删除结果） */
  work_dir_removed: boolean;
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
  /** 以下元数据由后续 API 扩展提供；旧响应缺失时页面按“未知”处理 */
  author?: string | null;
  committed_at?: string | null;
  lines_added?: number;
  lines_deleted?: number;
  files_changed?: number;
  risk_probability: number;
  risk_level: RiskLevel;
  features: Record<string, number | string | boolean | null>;
  top_factors: RiskFactor[];
}

/** 趋势看板的一个时间桶（API-05）。 */
export interface TrendPoint {
  /** 月份 `2026-05` 或 ISO 周 `2026-W18` */
  period: string;
  commits: number;
  defect_commits: number;
  /** 缺陷引入比例，0~1；当期无提交时为 0 */
  defect_rate: number;
  high_risk_commits: number;
}

/** 趋势看板的整体汇总（API-05）。 */
export interface TrendSummary {
  total_commits: number;
  defect_commits: number;
  /** 整体缺陷引入比例，0~1 */
  defect_rate: number;
  high_risk_commits: number;
  /** 高风险提交占比，0~1 */
  high_risk_share: number;
  /** 最近一个月相对上月的比例变化；不足两个月时为 null */
  defect_rate_delta: number | null;
}

/** 趋势粒度：按月或按周。 */
export type TrendGranularity = "month" | "week";

/** API-05 的响应数据。 */
export interface TrendResponse {
  repository_id: number;
  /** 后端新版本会返回；旧响应缺少时按 month 处理 */
  granularity?: TrendGranularity;
  /** 实际生效的窗口期数（月数或周数） */
  window?: number;
  months: number;
  points: TrendPoint[];
  summary: TrendSummary;
}

/** 单个模块的风险规模（API-07 按模块风险分布的条目）。 */
export interface ModuleRiskItem {
  /** 模块名：文件路径第一段目录，仓库根目录文件为 `(root)` */
  module: string;
  /** 该模块下的提交总数（一次提交触及多模块时在每个模块各计一次） */
  commits: number;
  /** 其中被评为高风险的提交数 */
  high_risk_commits: number;
  /** 高风险占比，0~1 */
  high_risk_share: number;
}

/** API-07 的响应数据。 */
export interface ModuleDistributionResponse {
  repository_id: number;
  /** 当前生效模型；无生效模型时接口已返回错误，故必有值 */
  model_run_id: number;
  /**
   * 按**提交数降序**返回，并列时按模块名字典序（后端保证顺序稳定）。
   * 无模块数据时为空数组，不是错误。
   */
  modules: ModuleRiskItem[];
}
