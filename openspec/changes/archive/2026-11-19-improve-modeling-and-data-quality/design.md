## Context

JIT 数据的正例率通常只有 5%~15%。如果训练时不处理类别不平衡，模型会倾向于把绝大多数提交判为无缺陷；同时，仓库特征表当前全是非空列，缺失值主要来自公开数据集或后续扩展，因此缺失策略要在训练组装样本时统一处理，而不是去改数据库里的原始值。

## Decisions

### D1：类别权重放在模型内部

- 逻辑回归：`class_weight="balanced"`
- 随机森林：`class_weight="balanced_subsample"`
- XGBoost：按训练集 `负例数 / 正例数` 设置 `scale_pos_weight`
- 朴素贝叶斯：固定 `priors=[0.5, 0.5]`

这样不改变数据分布，也不影响 AUC 的排序口径；主要影响按 0.5 阈值计算的 Recall/F1/Precision。

### D2：缺失值策略在训练组装阶段执行

`drop` 保持原行为；`zero`/`median`/`mean` 只用训练候选样本的统计量填充，再按时间切分。公开数据集的样本可以带缺失特征，由同一套策略处理。

### D3：缩放与特征选择只由训练集拟合

- 缩放：`minmax` 或 `z-score`，统计量写入 `model_run.config.normalization`；
- 特征选择：按训练集方差保留 Top-K 专家特征，语义特征始终保留；
- 选中列写入 `model_run.config.selected_features`，推理时按同一列序组装并复用缩放统计量。

### D4：Excel 复用 CSV 管线

导出先把现有 CSV 文本转成工作簿；导入把 XLSX 第一张表转成 CSV 文本，再走同一套哈希/标签校验与质量统计。这样列序、错误码与质量结论不会出现两套口径。

### D5：三层模型作用域

- 本仓库模型：`repository_id != NULL`，只服务本仓库；
- 全局兜底模型：`repository_id = NULL` 且 `data_source != public_dataset`，仓库无模型时回退；
- 公开数据集基准模型：`data_source = public_dataset`，默认只做对比，手动/自动提升后成为全局生效模型。

训练页的数据来源与模型作用域一一对应；预测页按三层分组，模型管理/评估用训练来源筛选。

### D6：视觉节奏收敛到组件令牌

SectionCard 与旧 Ant Card 共用同一套边框、圆角、阴影、标题字号与内边距；表格统一表头底色、行高和悬停色；表单控件统一 40px 高度与圆角；按钮/标签统一圆角与字重。
