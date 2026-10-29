## ADDED Requirements

### Requirement: 仓库详情查询

系统 SHALL 提供按仓库标识查询单个仓库详情的接口，返回该仓库的地址、任务状态、提交数上限、已解析提交数、高风险提交数、创建时间与最近分析时间；请求的仓库不存在时 MUST 返回错误码 REPOSITORY_NOT_FOUND。

#### Scenario: 查询已存在的仓库
- **WHEN** 用户按仓库标识请求仓库详情
- **THEN** 系统返回该仓库的状态、解析进度与高风险提交数，字段与仓库列表项保持一致

#### Scenario: 查询不存在的仓库
- **WHEN** 请求的仓库标识在系统中不存在
- **THEN** 系统返回错误码 REPOSITORY_NOT_FOUND

#### Scenario: 仓库尚未产生提交
- **WHEN** 仓库刚接入、尚未解析出任何提交
- **THEN** 系统返回已解析提交数与高风险提交数均为 0，不报错
