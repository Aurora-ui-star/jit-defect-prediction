## Why

仓库管理页的「操作」列有「移除」按钮，但它是**硬编码 `disabled` 的占位**，后端也没有任何删除接口——用户点不动，也不知道为什么。

这个占位来自 Figma 稿：设计稿上「查看提交 / 同步 / 移除」三项并列，还原时照抄了第三项，却没有对应实现。留一个永远灰着的按钮比不放更糟：用户会认为功能故障，而不是「尚未支持」。

同时这个能力本身是必要的：接入的仓库会随试用不断累积（当前本地库已有 7 个，其中多个是失败或演示残留的仓库，占着列表并让「选择仓库」下拉框变得难用），而系统目前**只能加不能减**。

## What Changes

- 新增 `DELETE /api/v1/repositories/{id}`：删除仓库及其全部派生数据（提交、特征、预测）。
- **级联删除由应用层显式完成**，不依赖数据库外键级联——SQLite 默认 `PRAGMA foreign_keys = 0`，`ON DELETE CASCADE` 在本地与测试环境不会触发，只靠数据库会留下孤立记录。
- 运行中（`RUNNING`）的仓库**拒绝删除**，返回 `REPO_ALREADY_ANALYZING`：此时 worker 正在写这张表，删掉会让它写向已消失的行。
- 删除成功后清理该仓库的本地克隆目录（`work_dir/<id>`），失败仅记日志，不影响接口结果。
- 前端「移除」按钮改为可用，点击弹二次确认，明示仓库地址与将删除的数据规模。

## Capabilities

### New Capabilities
- 无

### Modified Capabilities
- `repository-analysis`: 新增「仓库移除」需求

## Impact

- 接口：新增 1 个写接口，实现在 `backend/app/api/v1/endpoints/repositories.py`。
- 数据：删除 `repository` 及其下游 `commit` / `feature_vector` / `prediction` 三类记录；**无迁移、无新表**（外键的 `ondelete="CASCADE"` 已存在，此处只是不依赖它）。
- 不可逆：删除后无法恢复，因此接口不提供批量删除，前端必须二次确认。
- `model_run` 与 `dataset` 不受影响：前者是全局模型登记，后者是公开数据集导入记录，都不隶属单个仓库。
- 磁盘：清理 `work_dir/<id>` 克隆目录，避免删除后残留几十上百 MB。
