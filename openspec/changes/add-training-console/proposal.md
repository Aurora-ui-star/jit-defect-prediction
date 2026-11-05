## Why

《项目要求》附图 1 九宫格第 ④ 格「模型训练」要求「切分训练/测试集、比例可调、选算法、设超参数、多算法对比」。当前这一格**只有骨架没有血肉**：

- 训练**写死在离线分析管线里**（`app/offline/pipeline.py` 的 `_training`）——想再训一次只能把整个仓库重新克隆、解析、算特征，代价是几十分钟；
- 切分比例 `TRAIN_RATIO = 0.8` **写死在代码里**（`app/offline/samples.py`），用户改不了；
- 8 个模型**每次都全训**，不能只训其中两个；
- 超参数**全是常量**，界面上没有入口；
- 训练过程**没有可见的进度**，也没有每轮 loss / AUC 曲线——用户点完只能等，不知道是在跑还是卡死了；
- 页面上**没有训练入口**，当前只能通过「新建仓库」间接触发。

本变更把训练从分析管线里**拆出来**，做成可配置、可观察的独立动作：选仓库 → 选特征集 → 勾模型 → 调超参 → 调训练集比例 → 发起训练 → 看曲线 → 设为生效。

字段名由本变更的 `design.md` 定死，后端按其实现——与 `add-dataset-console` 同一做法，避免两边各猜一版。

## What Changes

- 向 `model-training` 能力域**新增**三项需求：训练请求可配置、训练进度与逐轮曲线、算法清单与超参元数据。
- 向 `web-console` 能力域**新增**一项需求：训练页。
- **新增接口 4 个**（契约见 `design.md`）：
  - `GET /algorithms`（算法清单 + 可调参数元数据，对应分工 B10 / C7）
  - `POST /repositories/{id}/train`（发起训练，对应 A1）
  - `GET /training-batches/{batch_id}`（训练进度、逐轮曲线、各模型指标）
  - `PUT /models/{model_run_id}/activate`（设为生效，对应现有「最优模型登记」的显式入口）
- `model_run` 表**新增 2 列**：`batch_id`（同一次训练的模型共享）、`config`（本次训练的完整配置 JSON）。
- **新增 1 张表** `training_epoch`（每轮 loss / 验证 AUC）。
- 训练**不再依赖重新克隆与解析**：只读库里已算好的特征。

## Capabilities

### New Capabilities
- 无

### Modified Capabilities
- `model-training`: 新增「训练请求可配置」「训练进度与逐轮曲线」「算法清单与超参元数据」三项需求
- `web-console`: 新增「训练页」需求

## Impact

- **接口清单**：本变更基线为 #47（`add-dataset-console`）之后的 19 个，本变更 +4 → **23 个**。
  > 三个并行变更合并后的总计：原有 12 + 登录 5（#46）+ 数据集 7（#47）+ 训练 4（本变更）= **28 个**。
  > 《产品设计文档》的接口清单与详细设计需按合并后的实际数量同步。
- **数据表**：`model_run` +2 列、新增 `training_epoch` 1 张。
  合并后的表数：原有 6 + `user`/`user_setting` 2（#46）+ `cleaning_run` 1（#47）+ `training_epoch` 1（本变更）= **10 张**。
- **新增错误码 3 个**：`TRAIN_CONFIG_INVALID`(400)、`INSUFFICIENT_LABELED_SAMPLES`(422)、`MODEL_RUN_NOT_FOUND`(404)。
- **前端**：新增 `TrainingPage`（替换现有占位骨架）与 `api/training.ts`；训练中轮询进度，完成后展示指标表与曲线。
- **不改动**：离线分析管线的默认训练行为保持不变（新建仓库仍会自动训一遍），本变更只是**额外**提供一条可配置的训练入口，避免破坏既有 454 个后端用例。
- **归档顺序**：本变更**追加**到既有 `model-training` 与 `web-console` 能力域，须在其后归档。
