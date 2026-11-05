## ADDED Requirements

### Requirement: 用户注册

系统 SHALL 允许用户以用户名、密码与昵称注册账号；用户名 MUST 唯一，密码 MUST 以加盐哈希形式存储，不得存储明文；注册成功后系统 SHALL 直接返回登录 token。

#### Scenario: 注册成功
- **WHEN** 用户提交未被占用的用户名、合法密码与昵称
- **THEN** 系统创建账号并返回 token 与用户信息

#### Scenario: 用户名已存在
- **WHEN** 用户提交已被占用的用户名
- **THEN** 系统拒绝注册并返回错误码 USERNAME_TAKEN

#### Scenario: 密码过短
- **WHEN** 用户提交的密码长度不足 6 位
- **THEN** 系统拒绝注册并返回参数校验错误

### Requirement: 用户登录

系统 SHALL 允许已注册用户以用户名与密码登录；凭证错误时 MUST 返回统一错误码 INVALID_CREDENTIALS，不得区分「用户不存在」与「密码错误」。

#### Scenario: 登录成功
- **WHEN** 用户提交正确的用户名与密码
- **THEN** 系统返回新的登录 token 与用户信息

#### Scenario: 密码错误
- **WHEN** 用户提交正确用户名与错误密码
- **THEN** 系统返回错误码 INVALID_CREDENTIALS

### Requirement: 身份校验

系统 SHALL 校验请求头中的 Bearer token；除健康检查与 `/auth/*` 外的接口 MUST 要求登录，未携带或 token 非法时返回错误码 UNAUTHORIZED。

#### Scenario: 未登录访问业务接口
- **WHEN** 请求未携带 Authorization 头或 token 已过期
- **THEN** 系统返回 UNAUTHORIZED，不执行业务逻辑

#### Scenario: 携带有效 token 访问
- **WHEN** 请求携带有效 token
- **THEN** 系统正常返回该用户可访问的数据

### Requirement: 用户设置持久化

系统 SHALL 按用户保存键值型设置（当前仓库、特征集、阈值、模型选择、清洗选项等），并允许读取与更新。

#### Scenario: 保存并恢复设置
- **WHEN** 用户更新设置后重新打开页面
- **THEN** 前端读取到上次保存的设置值
