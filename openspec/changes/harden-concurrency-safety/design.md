## Context

- `start_training` 先查询 PENDING/RUNNING 批次，再创建新批次，两步之间存在竞态；
- `run_prediction` 的 `persist_predictions` 在 SQLite 下并发 upsert 会撞唯一约束/锁；
- 集成测试使用真实 uvicorn + 临时 SQLite，可稳定复现。

## Decisions

### D1：应用层锁，限定单进程

用模块级 `threading.Lock()` 包住「检查 + 建批次」和「预测写库」，与当前单 worker 部署一致；
多进程部署时由数据库唯一约束和任务状态机兜底，并在文档中标注限制。

### D2：测试用 Barrier 制造同时到达

并发用例用 `threading.Barrier` 保证请求同时发出，避免「其实串行」的假并发。

## Risks

- 锁会降低同一进程内的预测/训练吞吐，但当前场景是课程演示与分析任务，可接受；
- 锁不跨进程，部署多 worker 时仍需数据库级保护。
