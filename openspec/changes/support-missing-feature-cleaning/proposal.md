## Why

数据清洗有三步：去重、处理缺失特征、处理不一致标注。真实 GitHub 仓库里：

- 提交哈希唯一，特征由程序计算，**不会出现重复或缺失**；
- 标签由 SZZ 自动生成，同一提交不会有两个标签，**不会出现标注冲突**。

因此用真实仓库测这三步永远是 `0 / 0 / 0`，无法验收。另外 `feature_vector` 的 14 列
当前是 `NOT NULL`，即使想导入脏样本也存不进去，「处理缺失特征」在数据模型层面不可测。

## What Changes

- 迁移 0025：`feature_vector` 的 14 维特征列改为可空（正常分析仍写满 14 维）
- 训练/预测遇到缺特征的样本跳过（训练已有过滤，预测新增跳过并计数），不再假设非空
- 新增「脏数据演示仓库」seed 脚本：一次性生成重复样本、冲突标注、缺失特征三类问题，
  并打印预期的前后统计，供演示与验收复现
- 补测试：缺失特征统计与清洗、预测跳过缺特征样本

## Capabilities

### New Capabilities

- `missing-feature-cleaning`：缺失特征样本可入库、可统计、可被清洗步骤排除

### Modified Capabilities

- 无

## Impact

- 数据：迁移 0025 放开 NOT NULL；正常分析写入的数据不受影响
- 接口：`GET /repositories/{id}/sample-stats` 的 `missing` 不再恒为 0；
  `POST /repositories/{id}/clean` 的 `drop_missing` 可实际排除样本
- 预测：缺特征的提交被跳过，`skipped` 计数增加
- 演示：`backend/scripts/seed_dirty_cleaning_demo.py` 可重复生成脏仓库
