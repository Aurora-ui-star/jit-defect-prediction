## 1. 数据层

- [x] 1.1 `model_run` 增加 `batch_id`（可空字符串，建索引）与 `config`（JSON 文本，可空），验证：迁移正反向可执行，既有记录两列为空不受影响
- [x] 1.2 新增 `training_epoch` 表（model_run_id、epoch、loss、val_auc），验证：同一 model_run 的 epoch 唯一，级联删除随 model_run 移除
- [x] 1.3 生成 alembic 迁移并核对既有表不受影响，验证：`alembic upgrade head` 在既有本地库上成功

## 2. 领域与服务

- [x] 2.0 超参定义与校验（C1）：`app/offline/hyperparams.py` 集中定义 8 种模型的可调参数（默认值、类型、范围），构造模型时校验并补齐默认值，参数直达算法实现；`GET /algorithms` 与训练侧共用同一份定义，验证：`tests/test_offline_hyperparams.py` 覆盖默认值、未知参数、类型不符与越界
- [x] 2.1 实现训练配置校验（feature_set 取值、models 键名、train_ratio 0.5~0.9、超参类型与范围），验证：单测覆盖每类非法输入并返回 TRAIN_CONFIG_INVALID
- [x] 2.2 实现「只读 feature_vector、不触发克隆与解析」的训练入口，验证：单测断言训练过程中未调用克隆与解析函数
- [x] 2.3 实现批次状态聚合（全 DONE 为 DONE、有 FAILED 为 FAILED、其余 RUNNING），验证：单测覆盖四类组合
- [x] 2.4 实现逐轮记录落库：模型 fit 增加 on_epoch 回调，深度模型每轮写入 training_epoch，经典模型不写；验证：	ests/test_api_training.py 断言深度模型 history 多轮、经典模型为空
- [x] 2.5 实现切换生效模型的原子操作，验证：单测断言切换后仅一个 is_active 为真，异常回滚后仍仅一个

## 3. 接口与在线服务

- [x] 3.1 实现 `GET /algorithms`，验证：接口测试断言 8 个算法齐全、无参数算法的 params 为空数组而非缺失
- [x] 3.2 实现 `POST /repositories/{id}/train`，验证：接口测试覆盖正常发起、比例越界、模型键非法、样本不足、仓库解析中、仓库不存在
- [x] 3.3 实现 `GET /training-batches/{batch_id}`，验证：接口测试覆盖 QUEUED/RUNNING/DONE/FAILED、切分结果、逐轮记录、批次不存在
- [x] 3.4 实现 `PUT /models/{model_run_id}/activate`，验证：接口测试断言切换后旧模型不再生效、模型不存在返回 MODEL_RUN_NOT_FOUND
- [x] 3.5 在错误码表登记 TRAIN_CONFIG_INVALID(400)、INSUFFICIENT_LABELED_SAMPLES(422)、MODEL_RUN_NOT_FOUND(404)，验证：错误码总数同步到文档

## 4. 前端数据层

- [x] 4.1 新建 `frontend/src/api/training.ts`，按 `design.md` 契约定义全部类型与请求函数，验证：类型与服务端字段逐一对应，无 any
- [x] 4.2 `feature_set` 取值复用 `api/samples.ts` 的 `FeatureSet`，验证：两处类型一致，不重复定义

## 5. 前端训练页

- [x] 5.1 页面骨架：仓库 + 特征集选择，未选仓库不发请求，验证：前端用例断言未选仓库时无 fetch 调用
- [x] 5.2 算法勾选与参数表单由 `GET /algorithms` 动态渲染（int/float/choice/bool 四类控件），验证：前端用例断言表单控件数量与参数元数据一致
- [x] 5.3 超参加前端校验：越界或空值即时标错并禁用提交，验证：前端用例断言非法值下提交按钮不可用
- [x] 5.4 训练集比例输入（0.5~0.9），越界拦下；训练后展示实际切分样本数，验证：前端用例断言越界被拦、完成后显示 train/test 两个数字
- [x] 5.5 发起训练并轮询进度，进入终态停止，离开页面停止，验证：前端用例断言成功后开始轮询、终态后不再请求
- [x] 5.6 轮询连续失败 5 次后停止并提示，验证：前端用例断言失败次数达阈值后不再发起请求
- [x] 5.7 逐轮曲线（loss / val_auc 双折线，SVG 手绘），无轮次算法显示「该算法无逐轮曲线」，验证：前端用例断言两类模型分别渲染
- [x] 5.8 多模型指标对比表，验证：前端用例断言表格行数与模型数一致、指标为 null 时显示「—」
- [x] 5.9 「设为生效」按钮与当前生效标记，验证：前端用例断言点击后下发正确 model_run_id
- [x] 5.10 样本不足时显示当前条数与所需条数，验证：前端用例断言提示含两个数字

## 6. 文档与规格一致性

- [ ] 6.1 同步《产品设计文档》：接口清单按合并后实际数量更新（新增 4 个）、表数 +1、错误码 +3
- [ ] 6.2 同步 `docs/README.md` 的版本说明
- [ ] 6.3 在设计文档补齐 `model_run.config` 与 `training_epoch` 的字段级设计

## 10. 系统级测试与验证

- [ ] 10.1 手工走查：对一个已分析仓库走完「勾两个模型 → 改超参 → 改比例 → 训练 → 看曲线 → 设为生效」全流程，验证：输出走查记录
- [ ] 10.2 手工走查：训练期间切走页面再回来，轮询已停止且状态仍正确，验证：走查记录可见
- [ ] 10.3 测试报告如实说明「训练不重跑解析」的前提（特征已算完）与其局限，验证：报告中可见该说明
