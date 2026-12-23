# Design: 支持未标注仓库的跳过标注分析与预测

## Context

见 `proposal.md`。当前仓库接入接口只接收 `url`、`max_commits`、`feature_sets`；离线管线固定执行 `SZZ 标注` 阶段并对所有提交写入 `is_defect_introducing`；仓库列表与详情没有「是否跳过标注」或「已标注提交数」字段；预测页的「未标注仓库」来源使用全量仓库列表。后端仓库预测服务本身不依赖标签，只需目标仓库有与模型特征集匹配的 `FeatureVector`。

## Goals / Non-Goals

- Goals：让仓库可以不经过 SZZ 标注直接产出可用于预测的特征；让前端能够可靠识别并选择未标注仓库；接入与再次同步不丢失设置。
- Non-Goals：不改变 SZZ 标注算法；不引入新的模型类型或训练流程；不自动为无标签仓库训练模型；不改变预测结果的风险阈值与模型选择规则。

## Decisions

- **仓库级持久化 `skip_labeling` 布尔列**（默认 `False`，迁移 `0033_repository_skip_labeling`，使用 `batch_alter_table` 加可空默认值列）。理由：跳过标注是仓库级配置，需要在重复分析、worker 重启与列表展示时保持一致；放在独立列而不是复用 `feature_sets` 等 JSON，便于查询并避免与数据表约束耦合。备选：只放在请求参数不落库——重复分析会丢失设置，否决。
- **接入请求 `skip_labeling: bool | None = None`**：新建仓库时 `None` 视为 `False`；已存在仓库时 `None` 表示保留既有值，显式布尔才更新。理由：前端同步（resync）只提交 `url` 与 `max_commits`，若用 `bool = False` 默认值会在每次同步时把已跳过标注的仓库重置为执行标注，无法满足「重复接入保留跳过设置」。
- **管线用 `PipelineConfig.labeling: bool = True` 开关控制标注阶段**，`run_pipeline` 在已拿到 repository 后按 `repository.skip_labeling` 用 `dataclasses.replace` 关闭标注，`default_steps` 的 `SZZ 标注` 启用条件为 `not config.train_only and config.labeling`。理由：阶段编排保持纯函数可测试；跳过标注后 `assemble_samples` 因标签为空自动得到 0 个样本，训练阶段按既有「样本不足」分支跳过，不报错。备选：在 `_label` 内部直接返回——该阶段仍会出现在进度中且语义不清，否决。
- **`labeled_commits` 通过 `Commit.is_defect_introducing IS NOT NULL` 计数**：在 `backend/app/services/repository.py` 新增计数函数，列表与详情 payload 复用。理由：与列表的 `commits` 计数口径一致，前端可按 `labeled_commits === 0` 严格筛选未标注仓库，不用猜测状态。
- **预测页未标注来源按 `labeled_commits === 0` 过滤**，字段缺失视为不符合条件（避免旧后端下把所有仓库误判为未标注）；选中的仓库不在当前来源列表时清空仓库选择并禁用按钮。理由：与后端字段契约对齐且避免误操作。

## Risks / Trade-offs

- [已有仓库的 `skip_labeling` 为 `False` 且迁移默认值] → 迁移 `server_default=sa.false()`，downgrade 删除列；SQLite 与 MySQL 上分别验证 upgrade/downgrade。
- [跳过标注后测试统计出现 `labeled_commits=0` 被前端误判] → 属于该功能预期；仓库列表展示「未标注」提示并在测试中覆盖。
- [重复接入显式传 `False` 会把跳过标注改回标注] → 契约明确「显式修改」会更新并重新排队；前端接入表单每次都会显式提交开关值，resync 不传该字段。

## Migration Plan

1. 新增迁移 `0033_repository_skip_labeling`（`down_revision` 指向当前 head `0032_model_soft_delete`）：`upgrade` 给 `repository` 加 `skip_labeling BOOLEAN NOT NULL DEFAULT false`；`downgrade` 删除该列。
2. 发布顺序：先迁移数据库，再部署后端（接口接受新字段并返回 `labeled_commits`），最后部署前端（开关与筛选）。
3. 回滚：downgrade 删除列；前端回退后忽略未知字段，后端接口对未携带 `skip_labeling` 的旧客户端按 `None` 处理。

## Open Questions

无。
