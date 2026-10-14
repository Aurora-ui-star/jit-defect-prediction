# delivery-engineering Specification

## Purpose
为项目提供规范与质量门禁、非功能需求的验证证据，以及可复现的容器化部署方式，保证交付过程可复现、可追溯、可审计。

## Requirements

### Requirement: 规范结构门禁

系统 MUST 在持续集成中校验 OpenSpec 规范的结构；规范结构不合格的变更 MUST 阻止合并。

#### Scenario: 规范结构不合格
- **WHEN** 提交的变更中存在缺少 Scenario 的 Requirement，或规范文件格式不合规
- **THEN** 持续集成的规范校验失败，该变更的合并被阻止

#### Scenario: 已归档变更的任务未完成
- **WHEN** 某已归档变更仍存在未勾选的任务
- **THEN** 规范校验失败并指出未完成的变更

### Requirement: 质量门禁

系统 SHALL 在持续集成中执行后端静态检查与单元测试、前端代码检查与测试；任一环节失败时 MUST 阻止合并。

#### Scenario: 测试失败
- **WHEN** 提交的代码导致任一单元测试失败
- **THEN** 持续集成失败，该变更的合并被阻止

#### Scenario: 代码风格不合规
- **WHEN** 提交的代码未通过静态检查或格式化校验
- **THEN** 持续集成失败，该变更的合并被阻止
