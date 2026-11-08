## 1. 数据层

- [x] 1.1 `repository` 增加 `threshold_high` / `threshold_medium`（迁移 0016），为空表示沿用全局设置

## 2. 服务与接口

- [x] 2.1 实现阈值读取：仓库配置优先，未配置回落全局设置
- [x] 2.2 实现 `PUT /repositories/{id}/threshold`：校验 `0 < medium < high < 1`，非法返回 THRESHOLD_INVALID
- [x] 2.3 配置后重算该仓库存量预测的风险等级
- [x] 2.4 仓库响应返回生效阈值
- [x] 2.5 离线预测落库按仓库阈值分级

## 10. 验证

- [x] 10.1 接口测试覆盖默认阈值、更新后重分级、medium ≥ high、仓库不存在
- [x] 10.2 预测落库单测覆盖按仓库阈值分级
