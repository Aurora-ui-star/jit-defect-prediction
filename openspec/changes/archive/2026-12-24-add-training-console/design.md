## 接口契约（唯一依据）

> 沿用既有响应信封 `{code, message, data, traceId}`，本节只描述 `data`。
> 时间 ISO 8601 带时区。特征集取值 `kamei14` / `kamei14+semantic`。
> 8 个模型键名与后端注册表一致：`logistic` `random_forest` `xgboost` `naive_bayes` `dnn` `lstm` `cnn` `transformer`。

### 1. 算法清单

```
GET /algorithms
```

**data**

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `algorithms[]` | array | 8 种算法，按「经典 → 深度」排序 |
| `algorithms[].key` | string | 模型键名，如 `random_forest` |
| `algorithms[].name` | string | 显示名，如「随机森林」 |
| `algorithms[].category` | string | `classic` / `deep` |
| `algorithms[].description` | string | 一句话适用场景 |
| `algorithms[].params[]` | array | 可调参数；无参数时为空数组（不省略字段） |
| `algorithms[].params[].key` | string | 参数名，与训练请求的 `hyperparams` 键一致 |
| `algorithms[].params[].label` | string | 界面标签 |
| `algorithms[].params[].type` | string | `int` / `float` / `choice` / `bool` |
| `algorithms[].params[].default` | any | 默认值 |
| `algorithms[].params[].min` | number \| null | `int`/`float` 的下界 |
| `algorithms[].params[].max` | number \| null | `int`/`float` 的上界 |
| `algorithms[].params[].step` | number \| null | 步长 |
| `algorithms[].params[].choices` | string[] \| null | `choice` 的候选值 |

**示例**

```json
{ "algorithms": [
  { "key": "random_forest", "name": "随机森林", "category": "classic",
    "description": "对非线性关系稳健，训练快，适合作为基线",
    "params": [
      { "key": "n_estimators", "label": "树的数量", "type": "int",
        "default": 200, "min": 10, "max": 1000, "step": 10, "choices": null }
    ] },
  { "key": "dnn", "name": "深度神经网络", "category": "deep",
    "description": "多层全连接，能拟合特征间的高阶交互",
    "params": [
      { "key": "epochs", "label": "训练轮数", "type": "int",
        "default": 30, "min": 1, "max": 200, "step": 1, "choices": null },
      { "key": "learning_rate", "label": "学习率", "type": "float",
        "default": 0.001, "min": 0.0001, "max": 0.1, "step": 0.0001, "choices": null }
    ] }
] }
```

> 前端**完全依据此接口动态渲染**参数表单——新增算法或参数时只改后端，前端不动。

### 2. 发起训练

```
POST /repositories/{repository_id}/train
```

**Body**

| 字段 | 类型 | 必填 | 默认 | 约束 |
| --- | --- | --- | --- | --- |
| `feature_set` | string | 否 | `kamei14` | `kamei14` / `kamei14+semantic` |
| `models` | string[] | 否 | 全部 8 种 | 元素须是算法清单里的 `key`；空数组等同未传 |
| `train_ratio` | float | 否 | 0.8 | 0.5 ~ 0.9 |
| `hyperparams` | object | 否 | `{}` | 键为模型 `key`，值为该模型的参数对象 |

**data**

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `batch_id` | string | 本次训练的批次标识，用于轮询进度 |
| `status` | string | 初始为 `QUEUED` |

**错误**

- `REPOSITORY_NOT_FOUND`(404)
- `TRAIN_CONFIG_INVALID`(400)：`train_ratio` 越界、`models` 含未知键、参数类型不符
- `INSUFFICIENT_LABELED_SAMPLES`(422)：已标注样本少于最小训练规模，`message` 须写明当前条数与所需条数
- `REPO_ALREADY_ANALYZING`(409)：该仓库正在解析，此时训练会读到不完整的特征

### 3. 训练进度与结果

```
GET /training-batches/{batch_id}
```

**data**

| 字段 | 类型 | 可空 | 说明 |
| --- | --- | --- | --- |
| `batch_id` | string | 否 | 批次标识 |
| `repository_id` | int | 否 | 对应仓库 |
| `status` | string | 否 | `QUEUED` / `RUNNING` / `DONE` / `FAILED` |
| `message` | string \| null | 是 | 失败原因或跳过说明；正常为 null |
| `config` | object | 否 | 回显本次配置：`{feature_set, models, train_ratio, hyperparams}` |
| `split` | object | 是 | `{train_samples, test_samples}`；尚未切分为 null |
| `models[]` | array | 否 | 每个被训练的模型一项 |
| `models[].model_run_id` | int \| null | 是 | 完成后写入的 `model_run` 主键；未完成或失败为 null |
| `models[].key` | string | 否 | 模型键名 |
| `models[].name` | string | 否 | 显示名 |
| `models[].status` | string | 否 | `PENDING` / `RUNNING` / `DONE` / `FAILED` |
| `models[].error` | string \| null | 是 | 该模型失败的原文 |
| `models[].metrics` | object \| null | 是 | `{auc, f1, precision, mcc, recall_at_20pct_loc, popt}`；未完成为 null |
| `models[].history[]` | array | 否 | 逐轮记录，无轮次概念的模型（如逻辑回归）为空数组 |
| `models[].history[].epoch` | int | 否 | 轮次，从 1 开始 |
| `models[].history[].loss` | float \| null | 是 | 训练损失 |
| `models[].history[].val_auc` | float \| null | 是 | 验证集 AUC |
| `models[].is_active` | bool | 否 | 是否为当前生效模型 |

**进度口径**：`status` 由后端维护，前端只读。**不要**在前端根据 `models[].status` 自己推断批次状态——两者可能短暂不一致，以 `batch_id` 的 `status` 为准。

**错误**：`TRAIN_CONFIG_INVALID`(400) 用于批次标识格式非法；批次不存在返回 404。

### 4. 设为生效

```
PUT /models/{model_run_id}/activate
```

**data**：返回更新后的模型记录，字段与 `GET /models` 的列表项一致（`id, name, model_type, feature_set, trained_at, metrics..., is_active`）。

**语义**：同一时刻**有且只有一个** `is_active = true`；激活新模型时后端须在同一事务里把旧的置为 false。

**错误**：`MODEL_RUN_NOT_FOUND`(404)。

---

## Goals / Non-Goals

**Goals:**

- 让九宫格 ④ 的四件事（切分比例、选算法、设超参、多算法对比）在界面上**都能操作**；
- 训练**不重跑克隆与解析**，只读库里已有特征——把「再训一次」的代价从几十分钟降到几十秒；
- 训练过程**可见**：进度、每轮 loss / AUC 曲线、各模型指标横向可对比。

**Non-Goals:**

- 不做训练任务的取消（本期只支持等待完成；取消需要中断正在跑的进程，成本高于收益）；
- 不做超参自动搜索 / 网格搜索（属研究性功能，课程周期内不做）；
- 不做分布式训练或多机调度；
- 不改动「新建仓库自动训练」这条既有链路——本变更是**增量入口**，不是替代。

## Decisions

### D1：训练任务用 `batch_id` 分组，不新增 `training_job` 表

**选择**：`model_run` 增加 `batch_id`（VARCHAR）与 `config`（JSON）两列；一次训练产生的多个 `model_run` 共享同一个 `batch_id`。

**理由**：①分组信息全部落在既有的 `model_run` 上，不引入一张只有几行的任务表；②`config` 直接挂在每条 `model_run` 上，单个模型也能追溯「它当时是怎么训出来的」；③查询批次只需 `WHERE batch_id = ?`，不需要 join。

**代价**：批次级别的状态（`QUEUED` / `RUNNING` / `FAILED`）没有独立存储位置，需由「该批次下所有模型的聚合状态」推导——已用规则约定：只要有一个模型 `FAILED` 且其余已完成则为 `FAILED`；全部 `DONE` 则 `DONE`；否则 `RUNNING`。该推导放在服务层，接口层只暴露结果。

### D2：训练与解析解耦，只读 `feature_vector`

**选择**：`POST /train` 不触发克隆、解析、语义编码，只从 `feature_vector` 读已算好的特征。

**理由**：这是「30 秒内完成一次训练」的前提（分工 A1 的验收标准）。若重跑解析，同一个仓库要再等十几分钟，用户根本不会用这个入口试参数。

**代价**：若仓库刚接入、特征尚未算完就点训练，会拿到空样本。→ 已在错误码 `INSUFFICIENT_LABELED_SAMPLES` 里覆盖；同时 `REPO_ALREADY_ANALYZING`(409) 拦住「解析进行中」的情况。

### D3：训练异步执行，前端轮询

**选择**：`POST /train` 立即返回 `batch_id`，训练在 worker 中执行；前端每 2 秒轮询 `GET /training-batches/{batch_id}`，进入 `DONE` / `FAILED` 后停止。

**理由**：8 个深度模型训练可能数十秒到几分钟，同步请求会超时（NF-1 对响应时间有要求）。项目已有 worker + 任务状态轮询的成熟模式（仓库解析走的是同一套），复用比新造一套合理。

**轮询策略**：2 秒间隔；连续 5 次请求失败即停止并提示（避免网络断开时无限重试）；页面切走时停止轮询。

### D4：逐轮曲线只对「有轮次概念」的模型给数据

**选择**：`history` 对深度模型（dnn/lstm/cnn/transformer）返回逐轮记录；经典模型（逻辑回归/随机森林/XGBoost/朴素贝叶斯）返回空数组。

**理由**：经典模型没有 epoch 概念，硬造一个「伪轮次」会让曲线误导用户。空数组 + 前端显示「该算法无逐轮曲线」比假数据诚实。

### D5：界面参数表单完全由 `GET /algorithms` 驱动

**选择**：前端不硬编码任何算法名或参数名，全部按 `algorithms[].params[]` 的 `type` 渲染控件（`int`/`float` → 数字输入，`choice` → 下拉，`bool` → 开关）。

**理由**：①新增算法只改后端；②`read`/`write` 两侧对参数名的理解天然一致（同一个来源）；③课程评委看「算法库」这一格时，动态渲染比硬编码更像"平台"而不是"写死的页面"。

## Risks / Trade-offs

- **`INSUFFICIENT_LABELED_SAMPLES` 会挡住很多仓库**：实测本机 jgit 只有 51 条已标注、13 条缺陷。→ 这正是 A2「全局模型兜底」要解决的问题。本期训练页**如实报错并显示当前样本数**，不静默失败；A2 落地后前端加「改用全局模型」的引导。
- **`batch_id` 聚合状态与单模型状态可能短暂不一致**：见 D1。→ 接口层保证只在「批次状态已确定」时才返回终态，前端以批次状态为准。
- **超参校验在前端做一遍、后端再做一遍**：重复但必要。前端拦明显错误（越界、空值）给即时反馈，后端是最后防线。
- **`model_run` 加 `config` JSON 列**：SQLite 支持 JSON 列（存为 TEXT），但无法建索引精确查询内部字段。本期无此需求，接受。
- **与 #47 的 `feature_set` 取值必须一致**：两处都用 `kamei14` / `kamei14+semantic`，本变更复用 `api/samples.ts` 已定义的类型，不重复定义。
