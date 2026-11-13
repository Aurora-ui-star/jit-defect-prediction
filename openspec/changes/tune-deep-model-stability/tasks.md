## 1. 深度模型默认口径

- [x] 1.1 `deep_models.HIDDEN` 由 16 改为 64，DNN 仍取 `DNN_HIDDEN = 64`，验证：单测断言四种深度模型未传超参时 `hidden == 64`
- [x] 1.2 训练页/超参表单的默认值改为引用模型常量：由 `feat/hyperparams-config` 把 `hyperparams.SPECS` 的 `hidden` 默认值与 `EPOCHS` / `LEARNING_RATE` 改为从 `deep_models` 读取，验证：该分支的 `test_默认值沿用各模型原有常量` 断言 `resolve()` 补齐的 `hidden` 与模型实例的默认 `hidden` 相等（C6 合入后即为 64）

## 2. 标签平滑

- [x] 2.1 新增 `LABEL_SMOOTHING = 0.05` 与 `smooth_labels(target)`，替换 `fit` 中的 `* 0.9 + 0.05`，验证：单测断言 `0 → 0.05`、`1 → 0.95`、形参 epsilon 可调
- [x] 2.2 训练循环改为调用 `smooth_labels`，验证：既有深度模型训练用例仍通过（口径不变）

## 3. 正例不足的全局模型兜底

- [x] 3.1 补端到端用例：样例仓库正例不足 → 跳过本仓库训练 → 预置生效全局模型 → 预测阶段产出预测记录且 `model_run_id` 指向全局模型，验证：`tests/test_offline_pipeline_training.py` 新增用例通过

## 4. 文档与规格一致性

- [x] 4.1 `docs/项目概览.md` 的「深度模型效果偏弱」风险行更新为「已统一隐层 64 + 标签平滑」，验证：文档与实际常量一致
- [x] 4.2 `docs/本周分工.md` 的 C6 条目补完成说明，验证：条目下写明默认值与实践结论

## 10. 系统级测试与验证

- [ ] 10.1 手工验证：在调试台对同一仓库重新训练，8 个模型的 AUC / F1 / Precision / MCC 均落在合理区间（AUC 明显高于 0.5），正例不足的仓库标注「使用全局模型」，输出走查记录
