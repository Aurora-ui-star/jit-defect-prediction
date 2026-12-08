## 1. 后端选优口径

- [x] 1.1 `register_best_model` 增加 `metric` 参数（`auc` / `popt`），缺失时回落 AUC，验证：单测覆盖按 Popt 选优、默认仍按 AUC、Popt 全缺失回落
- [x] 1.2 `validate_config` 接受并校验 `selection_metric`，非法值返回 `TRAIN_CONFIG_INVALID`，验证：接口测试断言 400/422 与错误码
- [x] 1.3 仓库训练、全局模型、两类特征集对比都透传该口径，验证：训练批次 `config` 中可见 `selection_metric`
- [x] 1.4 离线管线 `PipelineConfig.selection_metric` 参与本仓库最优模型选择，验证：单测断言 `popt` 时选 Popt 更高的模型

## 2. 前端

- [x] 2.1 训练页增加「最优模型口径」选择（AUC / Popt），默认 AUC 并持久化，验证：页面用例断言默认值与切换后请求体字段
- [x] 2.2 数据集训练路径不适用时禁用该控件，并说明原因，验证：页面用例断言禁用状态

## 3. 测试

- [x] 3.1 后端 `pytest` 全绿
- [x] 3.2 前端 `vitest`、`lint`、`build` 全绿

## 4. 文档与验证

- [x] 4.1 在训练页口径控件旁说明「只影响谁生效，不改各模型指标」，验证：文案可见
- [ ] 4.2 手工验证：同一仓库分别以 AUC / Popt 口径训练，确认生效模型可能不同，输出走查记录
