## Context

九宫格第 ②③ 格要求「展示收集好的数据集」与「能看每步清洗前后变化」，当前这两格都无法演示：样本查不出来（`/samples` 404）、没有清洗、标注链路不可见。

本变更的核心风险不是前端，而是**前后端对字段名的猜测**。所以本文件把六个接口的请求与响应字段逐项定死，作为双方的唯一依据：前端按此先行实现，后端按此对齐；**要改字段名先改本文件**，不要先改代码。

行为契约见 `specs/repository-analysis/spec.md` 与 `specs/web-console/spec.md`。

---

## 接口契约（唯一依据）

> 约定：所有接口沿用既有响应信封 `{code, message, data, traceId}`，本节只描述 `data` 的内容。
> 分页参数统一 `page`（从 1 开始）与 `size`（默认 20，上限 200）；分页响应统一 `{total, page, size, items}`。
> 时间一律 ISO 8601 带时区字符串。特征键沿用后端 `FEATURE_NAMES`（`f1_ns` … `f14_nuc`），与前端 `FEATURE_META` 一致。

### 1. 样本分页查询

```
GET /repositories/{repository_id}/samples
    ?page=1&size=20&feature_set=kamei14|kamei14%2Bsemantic&labeled_only=true|false
```

**Query**

| 字段 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `page` | int ≥1 | 否 | 1 | 页码 |
| `size` | int 1~200 | 否 | 20 | 每页条数 |
| `feature_set` | string | 否 | `kamei14` | `kamei14` / `kamei14+semantic` |
| `labeled_only` | bool | 否 | `false` | 只返回已标注样本 |

**data**

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| `total` | int | 否 | 满足条件的样本总数 |
| `page` | int | 否 | 回显页码 |
| `size` | int | 否 | 回显每页条数 |
| `items[]` | array | 否 | 样本列表 |
| `items[].commit_hash` | string | 否 | 提交哈希（40 位） |
| `items[].author` | string | 是 | 作者名 |
| `items[].committed_at` | string | 否 | 提交时间（ISO 8601） |
| `items[].label` | bool \| null | **是** | `true`=引入缺陷，`false`=未引入，`null`=未标注。**「未标注」必须用 null，不得用 false 代替** |
| `items[].features` | object | 否 | 14 维特征，键为 `f1_ns`…`f14_nuc`；某项取不到时为 `null`（不填 0） |

**示例**

```json
{
  "total": 8405, "page": 1, "size": 20,
  "items": [{
    "commit_hash": "e02e0010908774eba608694814f816d7e6eb75de",
    "author": "Matthias Sohn",
    "committed_at": "2025-07-28T21:09:34+00:00",
    "label": true,
    "features": { "f1_ns": 2, "f2_nd": 3, "f3_nf": 4, "f4_entropy": 0.46,
                  "f5_la": 12, "f6_ld": 3, "f7_lt": 820, "f8_fix": false,
                  "f9_ndev": 1, "f10_age": 260, "f11_sexp": 0.31,
                  "f12_rexp": 0.08, "f13_exp": 0.72, "f14_nuc": null }
  }]
}
```

**错误**：`REPOSITORY_NOT_FOUND`(404)。

### 2. 样本统计

```
GET /repositories/{repository_id}/sample-stats?feature_set=kamei14
```

**data**

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| `total` | int | 否 | 样本总数 |
| `labeled` | int | 否 | 已标注数 |
| `defects` | int | 否 | 缺陷样本数（`label = true`） |
| `positive_rate` | float \| null | 是 | `defects / labeled`；`labeled = 0` 时为 `null`（**不是 0**） |
| `duplicates` | int | 否 | 14 维特征完全相同的样本数（去重可清理的量） |
| `missing` | int | 否 | 含缺失特征的样本数 |
| `inconsistent` | int | 否 | 同一提交存在冲突标注的数量 |
| `last_cleaning_at` | string \| null | 是 | 最近一次清洗时间；从未清洗为 `null` |

> 后四个计数是「清洗能做什么」的量化依据，也用于清洗前后对比的「前」值。

### 3. 特征分布（清洗前后对比）

```
GET /repositories/{repository_id}/feature-distribution
    ?feature=f7_lt&stage=before|after&bins=10
```

**Query**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `feature` | string | 是 | 14 维特征键；未知键返回参数错误 |
| `stage` | string | 是 | `before` / `after` |
| `bins` | int 2~50 | 否 | 分桶数，默认 10 |

**data**

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `feature` | string | 回显特征键 |
| `stage` | string | 回显阶段 |
| `total` | int | 参与统计的样本数（剔除该特征为 null 的样本） |
| `bins[]` | array | 分桶，按 `from` 升序 |
| `bins[].from` | float | 桶下界（含） |
| `bins[].to` | float | 桶上界（不含，最后一桶含） |
| `bins[].count` | int | 落在该桶的样本数 |

**关键口径**：`stage=before` 与 `stage=after` MUST 使用**同一组桶边界**，否则两条分布无法比较。实现上以 `before` 的分位数为准生成边界，`after` 复用同一组。

**未清洗时的 `after`**：返回 `available=false` 与 `reason`，不返回空 `bins`。

### 4. SZZ 标注溯源

```
GET /commits/{commit_hash}/szz?repository_id=7
```

**data**

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| `commit_hash` | string | 否 | 被查询的提交 |
| `labeled` | bool | 否 | 该提交是否有标签（`label` 非 null） |
| `is_defect_introducing` | bool \| null | 是 | 与样本的 `label` 同源 |
| `defect_type` | string \| null | 是 | 缺陷类型；无类型信息为 `null` |
| `fix_commits[]` | array | 否 | 使之被标记的修复提交；`labeled=false` 时为空数组 |
| `fix_commits[].commit_hash` | string | 否 | 修复提交哈希 |
| `fix_commits[].committed_at` | string | 否 | 修复提交时间 |
| `fix_commits[].author` | string | 是 | 修复提交作者 |
| `fix_commits[].changed_lines` | int | 否 | 该修复提交的改动行数，用于说明「回溯依据」 |

**「没有链路」的表达**：`labeled=false`（或 `is_defect_introducing=false`）时 `fix_commits` 为空数组，前端据此显示「无溯源链路」。**不要**用 404 表达这种情况——「查过了但没有」和「查不到」是两件事。

**错误**：`COMMIT_NOT_FOUND`(404)。

### 5. 执行清洗

```
POST /repositories/{repository_id}/clean
```

**Body**

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `steps` | string[] | 是 | 要执行的步骤，取值 `dedupe` / `drop_missing` / `resolve_inconsistent`；数组为空返回参数错误 `CLEANING_OPTION_INVALID` |

**data**

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `steps` | string[] | 本次实际执行的步骤（回显） |
| `before` | object | 清洗前 `{total, labeled, defects}` |
| `after` | object | 清洗后 `{total, labeled, defects}` |
| `executed_at` | string | 执行时间，同时写入 `cleaning_run` |

> 只执行 `steps` 里列出的步骤；未列出的步骤不得改动数据。步骤语义：
> `dedupe` 标记 14 维特征完全相同的样本为重复；`drop_missing` 处理含缺失特征的样本；`resolve_inconsistent` 处理同一提交的冲突标注（保留最新并计冲突次数）。

**错误**：`REPOSITORY_NOT_FOUND`(404)、`CLEANING_OPTION_INVALID`(400)。

### 6. 按年标签分布
```
GET /repositories/{repository_id}/label-stats?granularity=year|month
```

**data**

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `granularity` | string | 回显粒度 |
| `buckets[]` | array | 按 `period` 升序 |
| `buckets[].period` | string | `year` 粒度用 `2024`；`month` 粒度用 `2026-05` |
| `buckets[].total` | int | 该期样本总数 |
| `buckets[].labeled` | int | 该期已标注数 |
| `buckets[].defects` | int | 该期缺陷数 |
| `buckets[].positive_rate` | float \| null | `labeled = 0` 时为 `null`，**不得填 0** |

> 与既有 `GET /repositories/{id}/trend` 的区别：`trend` 按**预测**结果统计风险等级，本接口按**标签**统计正例率。两者口径不同，不要合并。

### 7. 变更 diff

```
GET /commits/{commit_hash}/diff?file=path/to/File.java
```

**data**

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `commit_hash` | string | 提交哈希 |
| `file` | string | 回显文件路径 |
| `in_change` | bool | 该文件是否在本次提交的变更范围内 |
| `lines[]` | array | 变更行；`in_change=false` 时为空数组 |
| `lines[].line` | int | 行号（新文件行号；删除行用原文件行号） |
| `lines[].type` | string | `added` / `removed` / `context` |
| `lines[].content` | string | 该行原文（不含行尾换行） |

**错误**：`COMMIT_NOT_FOUND`(404)。

---

## Goals / Non-Goals

**Goals:**

- 让 ②③ 两格在页面上**点得到、说得清**：样本能翻页看、标签「未标注」与「非缺陷」区分开、清洗前后能对比；
- 字段名一次定死，避免前后端各自猜一版再返工（这是本周最大的隐性成本）；
- 清洗是**可选步骤**而不是默认行为——用户勾什么就执行什么，避免"偷偷改了数据"。

**Non-Goals:**

- 不做样本的手工编辑（改标签、改特征）——标签只能由 SZZ 或数据集导入产生；
- 不做在线归一化落库（`feature_scaler` 表属 `add-training-console`，本变更只要求清洗记录可追溯）；
- 不做数据集的删除与版本管理（属 `harden-delivery-and-performance` 的删除接口范畴）；
- 不做自动重训：清洗完成后不自动触发训练，由用户去训练页手动发起。

## Decisions

### D1：样本列表与统计拆成两个接口

**选择**：`/samples` 只返回分页数据，`/sample-stats` 单独返回聚合数字。

**理由**：统计里有 `duplicates` / `missing` / `inconsistent` 三个需要全表扫描的计数，塞进分页接口会让**每次翻页都全表扫一遍**。拆开后统计只在进页面与清洗后各查一次。

### D2：清洗结果落库（`cleaning_run` 表），不实时计算

**选择**：每次清洗写一条 `cleaning_run`（仓库、所选步骤、前后计数、执行时间）；`/feature-distribution?stage=after` 读该次清洗的结果快照。

**理由**：①「清洗前后对比」必须能对上同一次清洗，实时算会随时间漂移；②过程实践的评分要看「可追溯」，一条记录比一段日志有力。

**代价**：多一张表；清洗后若又有新样本进来，`after` 会是旧快照——已在 `sample-stats.last_cleaning_at` 里暴露时间，页面需显示「清洗于 X」。

### D3：分布对比用分位数分桶，`after` 复用 `before` 的边界

**选择**：`bins` 由 `before` 的等频分位点生成，`after` 用同一组 `from`/`to`。

**理由**：若各自独立分桶，两张图的柱子位置对不上，视觉上无法比较，等于白做。等频分桶还能避免 Kamei 特征长尾（如 `f7_lt` 从个位数到上万行）把柱子全压到第一桶。

### D4：SZZ 溯源独立接口，不并入 API-04

**选择**：`GET /commits/{hash}/szz` 独立于 `GET /commits/{hash}`（API-04）。

**理由**：溯源是**按需展开**才看的内容，评审员大部分时间只关心风险与解释；并入详情会抬高首屏数据量，与 NF-1 的响应时间要求冲突。与 `add-defect-localization` 对 API-09 的处理口径一致。

### D5：diff 接口同时服务「源码视图」与「行级定位」

**选择**：`GET /commits/{hash}/diff` 只返回行内容与行类型，不返回可疑度；可疑度仍由 API-09 提供，前端按行号把两者合并。

**理由**：①两个关注点分离——diff 是事实（这行改了什么），可疑度是推断（这行可能有问题）；②`add-defect-localization` 已定义 API-09 的响应结构，不重复定义、不产生两个真相。

### D6：`null` 与 `false`、`null` 与 `0` 必须区分

**选择**：`label` 未标注用 `null`；`positive_rate` 分母为 0 用 `null`；特征缺失用 `null`。

**理由**：这三处混淆都会导致**错误的业务结论**：把「未标注」显示成「非缺陷」会把正例率算低；把「无数据」显示成 0% 会让趋势图出现假的谷底；把缺失特征填 0 会让模型把"取不到"当成"真的是 0"。

## Risks / Trade-offs

- **`duplicates` / `inconsistent` 需要全表扫描**：8405 条尚可（毫秒级），十万级会明显变慢。→ 缓解：统计接口加短时缓存（60 秒），并在 `design` 里注明；样本量上来后再考虑落库预计算。
- **清洗会改动 `feature_vector`**：若直接删除重复行，历史预测结果会失去对应特征。→ 采用**标记而非删除**（`is_duplicate` / `is_excluded` 位），预测与训练只读未排除的样本；本变更只要求标记与计数可查。
- **`in_change=false` 与「空文件」不易区分**：已用显式 `in_change` 字段表达，前端必须据此提示，不能只看 `lines` 是否为空。
- **与 `add-auth-and-console-shell` 并行时的表数口径**：本变更新增 `cleaning_run`。若两者并行合并，表数从 6 → 8 → 9，文档同步时以合并后的实际表数为准。
