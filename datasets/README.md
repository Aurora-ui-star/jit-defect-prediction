# 公开数据集目录

把公开缺陷数据集 CSV 放在本目录，文件名需要与后端注册表一致：

| 数据集 | 文件名 | 来源 |
|---|---|---|
| Kamei JIT (2013) | `kamei2013_jit.csv` | Kamei 等，TSE 2013 |
| JIT-Defects4J | `jit_defects4j.csv` | https://github.com/awsm-research/JIT-Defects4J |

也可以用环境变量 `JIT_DATASETS_DIR` 指向其他目录（容器部署时使用）。

## 列名约定

必需列支持以下别名，表头不区分大小写，允许 UTF-8 BOM：

- 提交哈希：`commit_hash`、`commit`、`commit_id`、`sha`、`hash`
- 缺陷标签：`is_buggy`、`is_defect_introducing`、`buggy`、`label`
- 缺陷类型（可选）：`defect_type`、`bug_type`、`type`

标签取值：`1/0`、`true/false`、`yes/no`、`buggy/clean`。

## 导入后能做什么

导入会把样本写入 `dataset_sample`，数据集页可以查看标签与缺陷类型分布、分页浏览样本。
只有提交哈希能在某个仓库的已有提交中找到的样本，才能作为该仓库的训练标签；
数据集页会显示「匹配 / 总数」，匹配为 0 时只能用于浏览与质量分析。

原始 CSV 不纳入版本控制。

## Kamei 2013 原始 jit.zip

老师提供的 `jit.zip` 里是 6 个项目各自一份 CSV（`transactionid`、`commitdate`、
14 维特征、`bug`），与本系统的列名不一致。先运行合并脚本：

```powershell
python scripts/prepare_kamei_dataset.py --zip D:/Downloads/jit.zip --out datasets/kamei2013_jit.csv
```

脚本会生成带 `commit_hash`（`项目-transactionid`）、`project`、`committed_at`
和 14 维特征的合并 CSV，共 22.7 万条。随后在数据集页导入即可查看项目分布、
标签分布与前 10 条样本；展开样本行还能看到 14 维特征。

## 基准训练

数据集页 →「数据集资产」→「查看样本」→ 在抽屉里的「基准训练」选择项目和模型，
按提交时间切分后直接训练。基准模型使用数据集自带的 14 维特征，不绑定任何仓库，
默认也不会成为仓库的生效模型。
