## MODIFIED Requirements

### Requirement: 风险因素归因

系统 SHALL 对每次预测给出各 Kamei 特征的贡献度，并按贡献度降序取贡献最大的若干项作为 top 风险因素，同时给出每项对应的特征值。

对外的风险因素列表 MUST 只包含 14 个 Kamei 专家特征；代码语义向量（768 维）MUST 合并为一项汇总展示，不得逐维暴露无业务含义的列名（如 `s583`）。

归因在首次查看提交详情时按需计算并缓存；计算失败 MUST 记录可诊断的日志，但 MUST NOT 阻断风险概率与风险等级的返回。

#### Scenario: 输出 top 风险因素
- **WHEN** 用户查看一次高风险提交的归因结果
- **THEN** 系统返回按贡献度降序排列的风险因素列表，且每项都带有对应特征值

#### Scenario: 所有特征贡献度为零
- **WHEN** 某次预测的全部特征贡献度均为零
- **THEN** 系统返回空的风险因素列表，但不报错，由自然语言说明环节给出兜底说明

#### Scenario: 语义维度合并展示
- **WHEN** 模型输入包含 768 维代码语义向量
- **THEN** 风险因素列表中出现一项「语义特征（768 维合计）」，其贡献度为各语义维度之和，且列表中不出现任何形如 `s583` 的单维列名

#### Scenario: 纯 14 维特征集的归因
- **WHEN** 生效模型使用 kamei14 特征集，该提交没有语义向量
- **THEN** 系统仍按 14 维特征计算归因并返回风险因素，不因缺少语义向量而返回空列表

#### Scenario: 归因计算失败
- **WHEN** 首次查看详情时归因计算抛出异常（产物缺失、背景样本不足等）
- **THEN** 系统记录带异常堆栈的告警日志，详情响应仍正常返回风险概率与风险等级，风险因素为空列表

#### Scenario: 旧缓存含逐维语义列名
- **WHEN** 库内缓存的归因结果包含逐维语义列名
- **THEN** 系统识别其为旧格式，重新计算并按合并后的口径覆盖缓存

## ADDED Requirements

### Requirement: 可切换的 XAI 归因方法

系统 SHALL 支持至少两种 XAI 归因方法（`shap` 与 `lime`），并通过 `GET /commits/{commit_hash}` 的 `method` 查询参数选择；未指定时使用 `shap`。

两种方法产出的风险因素 MUST 具有完全一致的结构（相同的字段集合与语义），使前端无需按方法分支渲染。`method` 取值非法时系统 MUST 拒绝请求。

#### Scenario: 按 SHAP 获取归因
- **WHEN** 用户请求 `GET /commits/{commit_hash}?method=shap`
- **THEN** 系统返回 SHAP 归因结果，结构与默认请求一致

#### Scenario: 按 LIME 获取归因
- **WHEN** 用户请求 `GET /commits/{commit_hash}?method=lime`
- **THEN** 系统返回 LIME 归因结果，字段集合与 SHAP 结果完全一致，且至少给出一项风险因素

#### Scenario: 未指定方法
- **WHEN** 用户请求 `GET /commits/{commit_hash}` 且不带 `method`
- **THEN** 系统按 `shap` 计算并返回

#### Scenario: 非法方法名
- **WHEN** 用户请求 `method=anchor` 等未支持的方法
- **THEN** 系统拒绝请求并返回参数校验错误，不返回任何归因结果

#### Scenario: 两种方法的缓存互不覆盖
- **WHEN** 用户先后以 `shap` 与 `lime` 查看同一提交
- **THEN** 两种结果分别缓存，再次切换时不重复计算，且各自返回对应方法的结果
