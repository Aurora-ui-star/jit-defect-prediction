## ADDED Requirements

### Requirement: 仓库特征集配置

系统 SHALL 在创建仓库时保存用户勾选的特征集作为该仓库的特征提取与训练口径；系统 MUST 在重复接入或同步同一个已有仓库时保留既有特征集，除非调用方显式传入了新的特征集。旧客户端未传特征集时新建仓库可默认 `kamei14`，但不得把已有仓库的 `feature_sets` 覆盖为默认值。仓库接口返回的 `feature_sets` MUST 是当前生效且贯穿分析、样本、训练与导出的口径。

#### Scenario: 创建仓库保存特征集
- **WHEN** 用户创建仓库并提交 `feature_sets: ["semantic"]`
- **THEN** 仓库记录保存该特征集，后续分析按语义特征集提取特征

#### Scenario: 重复接入未传特征集
- **WHEN** 一个已有 `feature_sets: ["semantic"]` 的仓库被再次提交，请求体中省略了 `feature_sets`
- **THEN** 系统复用仓库记录并保留 `["semantic"]`，不覆盖为 `kamei14`

#### Scenario: 显式更新特征集
- **WHEN** 一个已有仓库被再次提交且请求体显式传入了 `feature_sets: ["kamei14", "semantic"]`
- **THEN** 系统更新仓库特征集并重新排队分析，后续分析与样本查询使用更新后的口径

#### Scenario: 旧客户端新建仓库
- **WHEN** 旧客户端创建一个新仓库且未传 `feature_sets`
- **THEN** 系统按默认值 `["kamei14"]` 保存
