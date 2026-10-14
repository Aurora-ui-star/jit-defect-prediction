## Why

课程要求样本集可导出，供复现实验与外部核对。没有导出能力，样本集只能留在数据库里，评审员与老师无法独立验证特征质量。

## What Changes

- 向 `feature-engineering` 能力域**新增**「样本集导出」需求：按特征集类型导出 CSV，列序固定，含提交标识、缺陷标签与所选特征集全部特征列。
- 实现 API-08「导出样本集（CSV 文件流）」。
- 明确导出接口的错误行为：`INVALID_FEATURE_SET`、`FEATURE_NOT_READY`、`REPOSITORY_NOT_FOUND`，无样本时返回表头完整的空 CSV。

## Capabilities

### New Capabilities
- 无

### Modified Capabilities
- `feature-engineering`: 新增样本集导出需求

## Impact

- 接口表新增 API-08（响应为 `text/csv` 文件流，非 JSON 信封）。
- CSV 列序成为对外契约：提交哈希 → 作者 → 提交时间 → 是否引入缺陷 → 缺陷类型 → Kamei 14 项 → 特征集标识（选语义特征集时再追加语义向量列）。
- 依赖 `add-semantic-features` 的特征集标识。
