/**
 * 后端错误码，与 `backend/app/core/errors.py` 的 `ErrorCode` 保持一致。
 *
 * 页面需要按错误码区分处理（如 PREDICTION_NOT_READY 要给「分析未完成」提示、
 * INVALID_URL 要定位到表单的地址字段），因此错误对象必须保留 code。
 * 后端新增错误码时此处需同步。
 */

export const ERROR_CODES = {
  /** 仓库地址格式非法 */
  INVALID_URL: "INVALID_URL",
  /** 提交数上限超出允许区间 */
  MAX_COMMITS_OUT_OF_RANGE: "MAX_COMMITS_OUT_OF_RANGE",
  /** 仓库无法访问 */
  REPO_UNREACHABLE: "REPO_UNREACHABLE",
  /** 仓库不存在 */
  REPOSITORY_NOT_FOUND: "REPOSITORY_NOT_FOUND",
  /** 提交哈希不存在 */
  COMMIT_NOT_FOUND: "COMMIT_NOT_FOUND",
  /** 离线分析尚未产出预测结果 */
  PREDICTION_NOT_READY: "PREDICTION_NOT_READY",
  /** 该仓库已有分析任务在执行 */
  REPO_ALREADY_ANALYZING: "REPO_ALREADY_ANALYZING",
  /** 任务派发失败 */
  TASK_DISPATCH_FAILED: "TASK_DISPATCH_FAILED",
  /** 触发限流 */
  RATE_LIMITED: "RATE_LIMITED",
  /** 服务内部错误 */
  INTERNAL_ERROR: "INTERNAL_ERROR",
  /** 特征集标识非法 */
  INVALID_FEATURE_SET: "INVALID_FEATURE_SET",
  /** 公开数据集不存在 */
  DATASET_NOT_FOUND: "DATASET_NOT_FOUND",
  /** 公开数据集已导入 */
  DATASET_ALREADY_IMPORTED: "DATASET_ALREADY_IMPORTED",
  /** 特征尚未就绪 */
  FEATURE_NOT_READY: "FEATURE_NOT_READY",
  /** 数据集质量校验未通过 */
  DATASET_QUALITY_CHECK_FAILED: "DATASET_QUALITY_CHECK_FAILED",
} as const;

export type ErrorCode = (typeof ERROR_CODES)[keyof typeof ERROR_CODES];
