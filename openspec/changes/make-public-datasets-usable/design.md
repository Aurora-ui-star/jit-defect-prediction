## Context

公开数据集导入的原实现把「数据集」当成一份登记表：只保存名称、来源、标签口径与一句质量结论。数据文件被 `.gitignore` 排除，需要用户手工放到 `datasets/`；即使导入成功，页面也看不到样本，训练也无法使用。用户因此无法判断导入是否有意义。

## Decisions

### D1：公开数据集与上传 CSV 共用 `dataset_sample`

两者都是「提交哈希 + 标签（+ 可选缺陷类型）」，没有理由维护两套存储。导入时把解析结果逐条写入 `dataset_sample`，删除数据集时依赖外键级联清理，训练页的 `dataset_id` 逻辑无需改动。

### D2：质量明细落库而不是只拼字符串

`dataset` 新增 `rows_total`、`rows_invalid`、`rows_duplicate`、`positives`。质量结论文本仍保留给用户看，但列表、统计和后续报告都读结构化字段，避免解析中文文本。

### D3：匹配度单独查询

公开数据集通常来自多个项目，导入成功不等于能用于当前仓库。新增 `GET /datasets/{id}/match?repository_id=N`，按 `commit_hash` 与目标仓库的提交求交集，返回总数、匹配数、未匹配数与匹配正例数。前端在用户选择仓库后展示，匹配为 0 时明确提示「只能浏览，不能参与训练」。

### D4：列名别名兼容

公开数据集常见 `commit`、`commit_id`、`sha`、`buggy`、`label` 等列名。加载器按「主列名 → 别名」顺序解析，同时对表头做去 BOM 与小写归一，降低手工放置数据文件时的失败率。

### D5：Kamei 原始格式的项目、时间与 14 维特征

老师的 `jit.zip` 使用 `transactionid`（项目内唯一）、`commitdate`、`bug` 与 `ns…sexp` 14 列。加载器把 `transactionid` 作为提交标识、`bug` 作为标签，并把 `ns/nm/nf/entropy/la/ld/lt/fix/ndev/pd/npt/exp/rexp/sexp` 映射到 `f1_ns…f14_nuc`；`project` 与 `committed_at` 一并落库。合并脚本会给 transactionid 加项目前缀，避免六个项目的主键冲突。

### D6：公开数据集是与仓库并列的训练数据源

数据集导入后不只是展示：`POST /datasets/{id}/train` 直接读取 `dataset_sample.features`，不需要克隆仓库或重算特征；按 `committed_at` 做时间切分，复用现有 8 模型训练与两类指标计算。基准模型 `repository_id=NULL`，`config.data_source="public_dataset"`，默认 `auto_activate=false`，避免与仓库/全局生效模型混淆。

### D7：数据来源在界面上显式呈现

数据集页顶部给出两条路径：自己收集（Git 仓库 + SZZ）与使用公开数据集（Kamei/JIT-Defects4J）。数据集预览区只保留样本/质量检查与「去模型训练」入口；基准训练表单统一放在模型训练页，避免同一套训练配置在两个页面重复维护。

## Risks / Trade-offs

- 大文件导入会写入大量样本 → 与 CSV 上传共用 50 万行上限；超过上限应拆分或改用采样。
- 公开数据集的提交标识可能不是 40 位 Git SHA → 匹配度会偏低，这是数据本身的口径问题，页面需要如实展示。
- 缺陷类型列并非所有数据集都有 → 缺少时显示「—」，不阻塞导入。
