## 关联

- OpenSpec change：`openspec/changes/<change-name>`
- Issue：close #

> 一个 change 对应一组 PR（一个任务一个 PR，都指向同一 change）。若本次变更未走 OpenSpec 流程，请先补充规范再提交。
> 合并前须至少 1 位非作者成员审阅，审阅意见须在 PR 中闭环。

## 变更类型

- [ ] feat 新功能
- [ ] fix 缺陷修复
- [ ] docs 文档
- [ ] test 测试
- [ ] refactor 重构
- [ ] chore 构建 / 工程化
- [ ] ci CI / 流水线

## 变更内容

<!-- 简述做了什么、为什么这样做（why 比 what 更重要） -->

## 影响范围

- [ ] 后端 / 算法
- [ ] 前端
- [ ] 数据库（含 Alembic 迁移）
- [ ] OpenSpec 规范
- [ ] 文档 / 工程化

## 验证方式

> 任务的完成不等于功能合格，必须有实际运行或测试证据支撑。

| 验证项 | 命令 / 操作 | 结果 |
|--------|------------|------|
| 规范校验 | `openspec validate <change> --strict` | |
| 单元测试 | `pytest -q` / `npm run test -- --run` | |
| 静态检查 | `ruff check .` / `npm run lint` | |
| 手工验证 | | |

## 自审清单

- [ ] 已更新对应的 OpenSpec 规范，且 `openspec validate` 通过
- [ ] 若本次归档 change，`openspec/specs/` 已与产品实际行为一致
- [ ] 已补充 / 更新测试，覆盖正常、边界与异常输入
- [ ] 未提交数据集、模型权重、`.env` 或任何密钥
- [ ] 提交信息符合 Conventional Commits

## 审阅者关注点

<!-- 请审阅者重点看什么？有哪些已知取舍、风险或未完成项？ -->
