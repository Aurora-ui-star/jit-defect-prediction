## 1. 数据层

- [x] 1.1 新增 `dataset_sample` 表（dataset_id、commit_hash、is_defect_introducing、created_at）与迁移 0014

## 2. 解析与质量

- [x] 2.1 解析两列 CSV：校验 7~40 位十六进制哈希；标签接受 true/false、1/0、yes/no，空值为未标注
- [x] 2.2 重复哈希去重并计数；非法行计数并给出首个问题
- [x] 2.3 生成质量结论：总行数 / 有效 / 无效 / 重复 / 正例数 / 正例率，写入 `dataset.quality_note`
- [x] 2.4 无有效行返回 DATASET_QUALITY_CHECK_FAILED；缺少必需列 / 非 UTF-8 返回 DATASET_UPLOAD_INVALID
- [x] 2.5 上传上限：文件 20 MB、数据 50 万行，超限返回 DATASET_UPLOAD_INVALID

## 3. 接口

- [x] 3.1 实现 `POST /datasets/upload`（text/csv，query 传 name / source），返回数据集与质量结论
- [x] 3.2 实现 `GET /datasets/{id}/samples` 分页查询；数据集不存在返回 DATASET_NOT_FOUND
- [x] 3.3 训练接入：`POST /repositories/{id}/train` 支持可选 `dataset_id`，用上传标签覆盖仓库标签，只取能与仓库特征匹配的提交

## 10. 验证

- [x] 10.1 接口测试覆盖 100 行上传、非法行与重复计数、缺列、全无效、BOM、未知数据集
