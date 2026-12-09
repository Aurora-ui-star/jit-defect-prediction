## ADDED Requirements

### Requirement: 上传扩展名校验

`POST /datasets/upload` 的 `name` 带扩展名时 SHALL 只接受 `.csv`。

#### Scenario: 伪装扩展名
- **WHEN** `name=evil.exe` 且内容为合法 CSV
- **THEN** 返回 400 `DATASET_UPLOAD_INVALID`

### Requirement: 数据集名称字符白名单

数据集名称 SHALL 只包含中英文、数字、空格与常见标点，拒绝引号、分号等字符。

#### Scenario: 注入式名称
- **WHEN** `name=' OR 1=1.csv`
- **THEN** 返回 400 `DATASET_UPLOAD_INVALID`，且不写入数据库
