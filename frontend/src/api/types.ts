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

/** 产出预测的模型来源：本仓库模型 / 跨仓库模型 / 全局模型。 */
export type ModelScope = "repo" | "cross" | "global" | "dataset";

/** API-03 的分页响应数据。 */
export interface RiskPredictionPage {
  /** 当前筛选条件下的总条数（非当前页条数） */
  total: number;
  page: number;
  size: number;
  /** 产出这批预测的模型，列表需展示当前生效模型标识 */
  model_run_id: number;
  /** 该模型的来源；旧后端不返回时前端按 `repo` 处理 */
  model_scope?: ModelScope;
  /** 跨仓库/全局模型所属的源仓库；本仓库模型为 null */
  model_source_repository_id?: number | null;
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

/** 分析过程中可被观测到的阶段（与后端 AnalysisStage 一致）。 */
export type AnalysisStage = "CLONE" | "PARSE";

/** 仓库实体，字段与 `repository` 表一致。 */
export interface Repository {
  id: number;
  /** 用户可见的独立序号；与数据库主键解耦。 */
  sequence_no?: number | null;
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
  /** 缺陷阈值：概率 ≥ 该值判为有缺陷；未配置时为 null，表示沿用全局 0.5 */
  threshold?: number | null;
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
  /** 高风险提交的修复建议（任务 7.14）；低风险提交为空数组 */
  fix_suggestions?: FixSuggestion[];
  /** 无建议时的说明（非高风险 / 缺少归因数据） */
  fix_suggestion_note?: string | null;
  /** 修复建议的免责说明：方向性提示，不是可直接应用的补丁 */
  fix_suggestion_disclaimer?: string;
}

/** API-04 中的一条修复建议，risk_factors 为它依据的风险因素。 */
export interface FixSuggestion {
  suggestion: string;
  risk_factors: string[];
}

/** API-09 的一条可疑代码行。 */
export interface LocalizationLine {
  file: string;
  line: number;
  /** 归一化到 0~1 的可疑度 */
  score: number;
  level: RiskLevel;
  /** 该行被列为可疑行的可读理由；后端未提供时为 null */
  reason?: string | null;
}

/** API-09 的响应数据。 */
export interface LocalizationResponse {
  commit_hash: string;
  available: boolean;
  /** 提示性说明：可疑度由归因分摊，不代表该行存在缺陷 */
  note: string;
  /** available=false 时的原因 */
  reason: string | null;
  lines: LocalizationLine[];
}

/** 提交 diff 中的一行源码。 */
export interface CommitDiffLine {
  line: number;
  type: "add" | "del" | "context" | string;
  content: string;
  in_change: boolean;
}

/** `GET /commits/{hash}/diff?file=` 的响应。 */
export interface CommitDiff {
  commit_hash: string;
  file: string;
  available: boolean;
  reason: string | null;
  lines: CommitDiffLine[];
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
  /** 趋势统计依据的模型（与风险列表同源） */
  model_run_id?: number | null;
  model_scope?: ModelScope;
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
  /** 该模型的来源作用域：本仓库 / 跨仓库 / 全局 */
  model_scope?: ModelScope;
  /**
   * 按**提交数降序**返回，并列时按模块名字典序（后端保证顺序稳定）。
   * 无模块数据时为空数组，不是错误。
   */
  modules: ModuleRiskItem[];
}

/** API-07 导入公开数据集的请求体。 */
export interface DatasetImportRequest {
  dataset_key: string;
  name?: string;
  source_url?: string;
  label_scheme?: string;
  clean?: boolean;
}

/** API-07 导入成功后登记的公开数据集。 */
export interface ImportedDataset {
  dataset_key: string;
  name: string;
  source_url: string | null;
  label_scheme: string | null;
  sample_count: number;
  rows_total?: number;
  rows_invalid?: number;
  rows_duplicate?: number;
  positives?: number;
  quality_note: string;
  imported_at: string;
  quality?: DatasetQuality;
}

/** 一次导入的质量明细；公开数据集与 CSV 上传共用同一口径。 */
export interface DatasetQuality {
  rows: number;
  valid: number;
  invalid: number;
  duplicates: number;
  positives: number;
  quality_note: string;
}

/** 数据集里的一条样本。 */
export interface DatasetSampleItem {
  commit_hash: string;
  is_defect_introducing: boolean | null;
  defect_type: string | null;
  source_project: string | null;
  committed_at: string | null;
  features: Record<string, number> | null;
}

/** 数据集标签与缺陷类型分布。 */
export interface DatasetSampleStats {
  total: number;
  labeled: number;
  positives: number;
  negatives: number;
  unlabeled: number;
  defect_types: Record<string, number>;
  projects: Record<string, { total: number; positives: number }>;
}

export interface DatasetSamplesPage {
  total: number;
  page: number;
  size: number;
  stats: DatasetSampleStats;
  items: DatasetSampleItem[];
}

/** 数据集与某个仓库的提交哈希匹配度。 */
export interface DatasetMatch {
  total: number;
  matched: number;
  unmatched: number;
  matched_positives: number;
}

/** 可导入的公开数据集及文件就绪状态。 */
export interface AvailableDataset {
  key: string;
  name: string;
  source_url: string;
  label_scheme: string;
  file_name: string;
  file_exists: boolean;
  imported: boolean;
  dataset_id: number | null;
}
