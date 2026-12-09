## Why

安全测试（SEC-003 / SEC-004）发现两处输入校验缺口：

- 把合法 CSV 命名为 `evil.exe`、Content-Type 设为 `application/octet-stream`，上传仍被接收（201）；
- 数据集名称 `' OR '1'='1` 被原样接收（201）。ORM 参数化查询没有产生 SQL 注入效果，
  但名称会进入列表、日志和导出，仍应限制字符集。

## What Changes

- 新增 `validate_dataset_name(name, require_csv)`：
  - 上传接口的 `name` 带扩展名时必须是 `.csv`，否则 400 `DATASET_UPLOAD_INVALID`；
  - 名称只允许中英文、数字、空格与 `. ( ) , - _`，拒绝引号/分号/尖括号等；
- 上传接口与公开数据集导入接口统一调用该校验；
- 安全测试脚本回归：SEC-003-dataset-name、SEC-004-extension 由「未拦截」变为「拦截」。

## Capabilities

### New Capabilities

- `dataset-name-validation`：数据集名称与上传扩展名校验

### Modified Capabilities

- 无

## Impact

- 接口：`POST /datasets/upload` 的名称带非 `.csv` 扩展名或非法字符时返回 400；
  `POST /datasets/import` 的 `name` 同样做字符白名单校验；
- 前端：正常上传文件名均为 `.csv`，无需改动；
- 数据：无迁移；
- 安全报告与用例证据同步更新。
