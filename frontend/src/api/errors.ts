/** 后端错误码，与《产品设计文档》2.2 全局错误码表保持一致。 */

export const ERROR_CODES = {
  /** 仓库不存在 */
  REPOSITORY_NOT_FOUND: "REPOSITORY_NOT_FOUND",
  /** 离线分析尚未产出预测结果 */
  PREDICTION_NOT_READY: "PREDICTION_NOT_READY",
  /** 提交哈希不存在 */
  COMMIT_NOT_FOUND: "COMMIT_NOT_FOUND",
} as const;

export type ErrorCode = (typeof ERROR_CODES)[keyof typeof ERROR_CODES];
