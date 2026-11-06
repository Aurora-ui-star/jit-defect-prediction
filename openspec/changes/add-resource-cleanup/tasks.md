## 1. 模型管理

- [x] 1.1 实现 `PUT /models/{id}/activate`：切换后旧模型不再生效，模型不存在返回 MODEL_RUN_NOT_FOUND
- [x] 1.2 实现 `DELETE /models/{id}`：生效模型拒绝删除（MODEL_ACTIVE），删除记录时同步删除 `{id}.pkl`

## 2. 数据集与仓库

- [x] 2.1 实现 `DELETE /datasets/{id}`：只删登记，不存在返回 DATASET_NOT_FOUND
- [x] 2.2 实现 `DELETE /repositories/{id}`：级联删除提交 / 特征 / 预测 / 模型，并清理模型产物

## 3. 产物清理

- [x] 3.1 实现孤儿产物清理：删除没有对应 model_run 记录的 `.pkl`
- [x] 3.2 启动清理默认关闭（`JIT_CLEANUP_ORPHANS_ON_START=false`）；即使开启，模型表为空时不做任何删除

## 10. 验证

- [x] 10.1 接口测试覆盖切换生效、删除生效模型被拒、删除记录与产物、级联删除仓库、孤儿清理
- [x] 10.2 测试覆盖「库为空时不删文件」与「库非空时只删孤儿」两种情形
