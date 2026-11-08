## 1. 同步能力

- [x] 1.1 实现仓库巡检：只处理 `DONE` 仓库，`git pull` 后比较远端 HEAD 与最近入库提交
- [x] 1.2 发现新提交时把仓库改回 `QUEUED` 并重置进度；没有新提交不重复分析
- [x] 1.3 单个仓库拉取/读取失败只记日志，不影响其他仓库与 worker 主循环

## 2. 集成

- [x] 2.1 worker 主循环按间隔执行巡检，开关与间隔可由 `JIT_SYNC_ENABLED` / `JIT_SYNC_INTERVAL_SECONDS` 配置
- [x] 2.2 CLI 支持 `--sync` 与 `--sync-interval` 覆盖
- [x] 2.3 `.env.example` 登记两个变量

## 10. 验证

- [x] 10.1 测试覆盖：有新提交重新排队、无新提交跳过、非 DONE 仓库跳过、无历史提交时重新排队
