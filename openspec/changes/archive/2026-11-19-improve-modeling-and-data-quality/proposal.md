## Why

对照「典型机器学习系统」流程图，当前实现还有四个明显缺口：

- 缺陷样本只占约 12%，但逻辑回归/随机森林/XGBoost/朴素贝叶斯没有做类别不平衡处理，模型容易偏向多数类；
- 本地数据只支持 CSV，导出也只有 CSV，缺 Excel；
- 训练只能丢弃缺失特征样本、只能 min-max 缩放，也没有特征选择；
- 指标选择虽然后端已支持 `metrics` 参数，但页面与文档没有把它当成完整能力说明。

## What Changes

- 经典模型加入类别不平衡处理：逻辑回归/随机森林使用 `class_weight`，XGBoost 使用 `scale_pos_weight`，朴素贝叶斯使用均衡先验。
- 数据集上传支持 XLSX，样本集与风险清单支持导出 XLSX。
- 训练配置新增缺失值策略（跳过/填 0/中位数/均值）、特征缩放（min-max/Z-score）与特征选择（按训练集方差保留 Top-K）。
- 选中的特征与缩放统计写入 `model_run.config`，推理阶段按同一列序与统计量变换。
- 指标选择继续使用 `/models?metrics=...`，前端评估页按勾选指标请求。
- 模型统一为「本仓库 / 全局兜底 / 公开数据集基准」三层作用域，训练页新增全局兜底来源。
- 统一全站页头、卡片、表格、表单、按钮与标签的视觉令牌。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `model-training`: 新增类别不平衡处理、缺失值策略、Z-score 缩放、方差特征选择与推理一致性。
- `dataset-upload`: CSV 上传扩展为 CSV/XLSX。
- `web-console`: 训练配置新增预处理控件，样本/风险导出新增 Excel。

## Impact

- 后端：`classic_models.py`、`training_batches.py`、`normalization.py`、`prediction_run.py`、`pipeline.py`；新增 `excel_io.py` 与 `openpyxl` 依赖。
- 前端：训练页预处理控件、CSV/Excel 上传、样本与风险 Excel 导出。
- 测试：经典模型权重、XLSX 导入导出、缺失填充/标准化/特征选择。
