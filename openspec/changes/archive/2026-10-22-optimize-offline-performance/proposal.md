## Why

离线管线的实测耗时超过 NF-1 的硬指标：在 150 提交的合成仓库上外推到 2000 提交，**14 维特征约 11.2 分钟**（NF-1 要求 ≤ 10 分钟），单看规模与分散度 7 项也要 6.2 分钟；语义特征逐条编码在 CPU 上则需 30 分钟以上。根因是**每个提交、每个文件都要新起一个 `git` 进程**（Windows 上每次约 97ms），2000 提交会累积数千次进程调用。

演示需要**现场跑完整链路**，所以性能不是优化项而是交付前提。

## What Changes

- **Git 访问层**：
  - 用一次 `git log --numstat` 取回全部提交的文件级增删行，替代逐提交 `git show --numstat`；
  - 用 `git cat-file --batch` 一次读取多个 `父提交:文件` 的内容计算 `LT`，替代逐文件 `git show`；
  - `history_before` / `commit_info` 改走已缓存的时间线索引，去掉每提交的 `rev-list` 与重复 `show`。
- **语义特征层**：`TransformersCodeEncoder` 改为**批处理编码**（默认 32 条/批），并允许配置截断 token 数。
- 产出**优化前后基准对比**（2000 提交），作为 NF-1 的验证证据。

## Capabilities

### New Capabilities
- 无

### Modified Capabilities
- 无（**行为不变**：本次仅替换数据获取方式与批处理，特征取值、特征集标识、截断语义均保持不变，故 `skip_specs: true`）

## Impact

- 仅改动 `app/offline/repo.py`、`app/offline/features.py`、`app/offline/semantic.py` 及其测试；对外接口与数据库结构不变。
- 基准脚本与优化前后数据将附在 PR 中，并与 `harden-delivery-and-performance` 的 `10.5`/`10.6` 验证口径一致。
- 风险：批量读取需要正确处理二进制文件与不存在的路径（按 0 计），由单测覆盖。
