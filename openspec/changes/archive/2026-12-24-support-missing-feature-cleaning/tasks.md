## 1. 数据模型

- [x] 1.1 迁移 0025：feature_vector 14 列改为 nullable
- [x] 1.2 模型映射同步改为可空

## 2. 读取路径判空

- [x] 2.1 A6 预测跳过缺特征提交，skipped 计数
- [x] 2.2 离线管线预测跳过缺特征提交并在 notes 报告
- [x] 2.3 训练沿用 `_sample_from_row` 过滤

## 3. 演示数据与测试

- [x] 3.1 新增 `backend/scripts/seed_dirty_cleaning_demo.py`：重复 / 冲突 / 缺失三类样本
- [x] 3.2 测试：缺失特征统计、`drop_missing` 排除、预测跳过
- [x] 3.3 本地生成演示仓库并用接口验证统计与清洗前后变化（100 → 58，三类归零）

## 4. 验证

- [x] 4.1 后端全量测试、ruff、OpenSpec 校验通过
- [x] 4.2 CI 四项全绿（PR #108 已合入 dev，四项 CI success）
