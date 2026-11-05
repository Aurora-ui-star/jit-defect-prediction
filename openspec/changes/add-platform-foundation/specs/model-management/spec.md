## ADDED Requirements

### Requirement: 算法清单

系统 SHALL 提供 8 种预测算法的清单，包含名称、类别（经典 / 深度）、可调参数（名称、类型、默认值、范围）与简介，供训练页动态生成「算法勾选 + 参数输入」表单。

#### Scenario: 查询算法清单
- **WHEN** 已登录用户请求算法清单
- **THEN** 系统返回 8 种算法，经典机器学习与深度学习各 4 种，每种至少有一个可调参数

#### Scenario: 未登录查询
- **WHEN** 未携带有效 token 请求算法清单
- **THEN** 系统返回 UNAUTHORIZED
