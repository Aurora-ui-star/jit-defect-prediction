## ADDED Requirements

### Requirement: Excel 样本上传与导出

系统 SHALL 接受 XLSX 样本文件，MUST 使用与 CSV 相同的哈希校验、标签解析、去重与质量统计。样本集与风险清单 SHALL 支持导出 XLSX。

#### Scenario: 上传 XLSX
- **WHEN** 用户上传包含 `commit_hash` 与 `is_defect_introducing` 两列的 XLSX
- **THEN** 系统按与 CSV 相同口径解析并返回样本数与质量结论

#### Scenario: 导出 XLSX
- **WHEN** 用户选择导出 Excel
- **THEN** 下载文件的扩展名为 `.xlsx`，首行为与 CSV 相同的列名
