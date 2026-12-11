# 前后端联调证据：各页面实际发出的接口调用

- 记录时间：2026-12-08 23:55（本机）
- 账号：weidongchuan（本人账号）
- 被测仓库：#5 apache/activemq（2010 提交 / 89 条有缺陷）
- 记录方式：逐页打开系统，采集该页实际发出的 `/api/v1` 请求（方法、路径、状态码）

> 页面截图见同目录 `integration_*_main.png`，可与本表逐条对照，确认前端调用与后端契约一致。

## 仓库管理（integration_repositories_main.png）

| 方法 | 路径 | 状态 |
| --- | --- | --- |
| GET | `/api/v1/health` | 200 |
| GET | `/api/v1/auth/me` | 200 |
| GET | `/api/v1/repositories?page=1&size=20` | 200 |
| GET | `/api/v1/algorithms` | 200 |

## 数据集（integration_datasets_main.png）

| 方法 | 路径 | 状态 |
| --- | --- | --- |
| GET | `/api/v1/repositories?page=1&size=20` | 200 |
| GET | `/api/v1/repositories/8` | 200 |
| GET | `/api/v1/repositories/8/sample-stats` | 200 |
| GET | `/api/v1/repositories/8/label-stats` | 200 |
| GET | `/api/v1/repositories/8/samples?page=1&size=20` | 200 |
| GET | `/api/v1/datasets` | 200 |

## 模型训练（integration_training_main.png）

| 方法 | 路径 | 状态 |
| --- | --- | --- |
| GET | `/api/v1/repositories?page=1&size=20` | 200 |
| GET | `/api/v1/repositories/8` | 200 |
| GET | `/api/v1/algorithms` | 200 |
| GET | `/api/v1/models?page=1&size=100` | 200 |

## 模型评估与管理（integration_evaluation_main.png）

| 方法 | 路径 | 状态 |
| --- | --- | --- |
| GET | `/api/v1/repositories/8` | 200 |
| GET | `/api/v1/models?page=1&size=100` | 200 |
| GET | `/api/v1/repositories/8/risk-distribution` | 200 |

## 预测（integration_predict_main.png）

| 方法 | 路径 | 状态 |
| --- | --- | --- |
| GET | `/api/v1/repositories/8` | 200 |
| GET | `/api/v1/models?page=1&size=100` | 200 |
| GET | `/api/v1/repositories/8/predictions?page=1&size=1` | 200 |

## 风险提交（integration_risks_main.png）

| 方法 | 路径 | 状态 |
| --- | --- | --- |
| GET | `/api/v1/repositories/8` | 200 |
| GET | `/api/v1/repositories/8/predictions?page=1&size=20` | 200 |
| GET | `/api/v1/models?page=1&size=100` | 200 |

## 提交详情（integration_detail_main.png）

| 方法 | 路径 | 状态 |
| --- | --- | --- |
| GET | `/api/v1/commits/172c79de6ddb7249126b9d09c31a167bdf4361a1` | 200 |
| GET | `/api/v1/commits/172c79de6ddb7249126b9d09c31a167bdf4361a1/localization` | 200 |
| GET | `/api/v1/repositories/8` | 200 |

## 趋势概览（integration_dashboard_main.png）

| 方法 | 路径 | 状态 |
| --- | --- | --- |
| GET | `/api/v1/repositories/8` | 200 |
| GET | `/api/v1/repositories/8/trend` | 200 |
| GET | `/api/v1/repositories/8/risk-distribution` | 200 |
