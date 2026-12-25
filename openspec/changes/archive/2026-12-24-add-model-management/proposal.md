## Why

《项目要求》附图 1 九宫格第 ① 格「数据库存储」明确要求存「**已训练模型**」与「**算法库**」，第 ④ 格要求「**多算法对比**」。当前系统这两点都演示不了：

- 训练已能产出多条 `model_run` 记录，但**界面上看不到模型清单**——不知道训过几次、哪几个算法、各自指标如何；
- `GET /models` 接口**一直存在且字段完整**（名称、类型、特征集、训练时间、6 个指标、是否生效），但**前端从未调用过**（实测 `grep "/models" frontend/src` 为空）；
- 想对比两个模型只能查数据库，无法在页面上横向比较；
- 想换一个生效模型也没有入口。

这一格实际上**不缺后端**——接口早就有了，缺的是页面。因此本变更**不新增任何接口**，只补前端，是当前依赖链上唯一能独立交付的一块。

## What Changes

- 向 `model-training` 能力域**新增**一项需求：模型清单与多模型对比（按指标排序、勾选对比）。
- 向 `web-console` 能力域**新增**一项需求：模型管理页。
- **不新增接口**：复用既有 `GET /models`（API-06）；「设为生效」复用 `add-training-console` 定义的 `PUT /models/{model_run_id}/activate`。
- **明确不做删除**：`DELETE /models/{id}` 属 `harden-delivery-and-performance` 的范畴（分工 B9），本变更只把按钮置灰并说明依赖，避免给出点了没反应的按钮。

## Capabilities

### New Capabilities
- 无

### Modified Capabilities
- `model-training`: 新增「模型清单与多模型对比」需求
- `web-console`: 新增「模型管理页」需求

## Impact

- **接口清单不变**（仍为既有 12 个 + 各并行变更新增的数量）。
- **不新增数据表、不新增错误码**。
- 前端新增 `ModelManagementPage`；`api/models.ts` 补齐 `fetchModels` 的调用（该文件在 `feat/risk-list-model-name` 中已建立，本变更在其基础上扩展）。
- 依赖：`add-training-console` 的 `PUT /models/{id}/activate`（否则「设为生效」不可用，本变更会把它置灰并注明依赖）。
- 归档顺序：本变更**追加**到既有 `model-training` 与 `web-console` 能力域，须在其后归档。
