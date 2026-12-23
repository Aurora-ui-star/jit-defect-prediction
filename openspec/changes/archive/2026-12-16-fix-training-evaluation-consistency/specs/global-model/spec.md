## MODIFIED Requirements

### Requirement: 全局模型训练

系统 SHALL 支持用所有仓库的已标注样本训练全局模型（`model_run.repository_id` 为空）；训练阶段 MUST 只产出全局模型并留存测试集打分，不写入评估指标、不切换生效模型。全局模型训练完成且系统尚无生效全局模型时，MUST 从本次训练完成的模型中按 id 最小确定一个默认生效模型（不比较 AUC）；评估完成后由评估动作按 AUC 登记生效模型。

#### Scenario: 训练全局模型
- **WHEN** 用户触发 `POST /models/global`
- **THEN** 系统用全部仓库样本训练所选模型，返回全局模型记录且 `repository_id` 为 null

#### Scenario: 没有可用样本
- **WHEN** 所有仓库都没有已标注且特征完整的样本
- **THEN** 系统返回 INSUFFICIENT_LABELED_SAMPLES

#### Scenario: 模型取值非法
- **WHEN** 请求里的模型键不在注册表中
- **THEN** 系统返回 TRAIN_CONFIG_INVALID

#### Scenario: 尚无生效全局模型
- **WHEN** 系统中没有任何生效的全局模型，且一次全局模型训练完成
- **THEN** 本次训练完成的模型中 id 最小的模型 `is_active` 为真，其余全局模型为假

#### Scenario: 已有生效全局模型
- **WHEN** 系统已有生效的全局模型，且一次全局模型训练完成
- **THEN** 保持原生效全局模型不变，新模型等待评估
