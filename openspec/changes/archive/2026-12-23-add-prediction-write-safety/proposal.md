# 预测写入与清理安全（P3 第一段）

## Why

预测的写路径现在是「先删本仓库旧预测、再写新预测」，中间没有任何互斥：两个请求同时跑，
后一个的删除会把前一个刚写的行扫掉，表现为「预测完条数不对」「列表忽多忽少」。模型清理
也有类似问题——先删 `.pkl` 再提交事务，事务一旦回滚，数据库里还有模型、文件却没了。

## What Changes

- 新增按仓库串行化的写锁 `backend/app/services/locks.py`：MySQL 用 `GET_LOCK`/`RELEASE_LOCK`，
  其它数据库退化为进程内锁；预测的「删除 + 写入」与模型清理都在锁内完成。
- 模型清理改为「先提交数据库、再删产物文件」，删文件失败只留孤儿文件，不影响数据一致性。
- 锁获取失败（超时）返回明确错误，不再无声竞争。

## Impact

- 受影响的规范：`analysis-pipeline`（新增「预测写入串行化」「清理产物后置删除」）。
- 受影响的代码：`backend/app/services/locks.py`、`backend/app/services/prediction_run.py`、
  `backend/app/offline/pipeline.py`、`backend/app/services/model_cleanup.py`。
- 兼容性：无表结构变更；SQLite 下为进程内锁，适合单进程部署与测试。
