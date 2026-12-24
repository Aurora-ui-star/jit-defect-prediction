## ADDED Requirements

### Requirement: 仓库接入不受数量配额限制

系统 MUST NOT 对每账号的仓库数量设置固定上限；账号已有仓库数量达到或超过任何历史默认阈值时，新的仓库接入请求仍 MUST 正常受理，不得返回 `QUOTA_EXCEEDED`。

#### Scenario: 仓库数量超过原默认上限仍可接入

- **WHEN** 某账号名下已有 20 个及以上仓库，并再次调用 `POST /api/v1/repositories` 接入一个新的公开 GitHub 仓库
- **THEN** 请求不因仓库数量被拒绝，不返回 403 `QUOTA_EXCEEDED`
- **AND** 新仓库按正常的地址、提交数上限等业务校验处理并进入队列
