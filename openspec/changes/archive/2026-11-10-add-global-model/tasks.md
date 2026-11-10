## 1. 训练

- [x] 1.1 实现全局模型训练：读取所有仓库已标注特征，按比例切分，训练所选模型
- [x] 1.2 训练结果写 `model_run`（`repository_id=NULL`、`batch_id`、`config`、`status`），最优者设为生效
- [x] 1.3 新增 `POST /models/global`，非法配置返回 TRAIN_CONFIG_INVALID，样本不足返回 INSUFFICIENT_LABELED_SAMPLES

## 2. 兜底与标注

- [x] 2.1 本仓库无可用模型时，风险列表回退到全局模型
- [x] 2.2 离线预测阶段在无本仓库模型时使用全局模型产物
- [x] 2.3 风险列表响应增加 `model_scope`（repo / global）

## 10. 验证

- [x] 10.1 测试覆盖全局训练成功（有 ML 依赖时）、非法模型、无样本
- [x] 10.2 测试覆盖风险列表的 repo / global 来源标注
