## 1. 实现

- [x] 1.1 `utils/repositories.ts` 增加 `POLL_MAX_DURATION_MS` 与 `POLL_MAX_TIMES`
- [x] 1.2 `RepositoryListPage` 轮询计数达上限后停止，并切换提示文案
- [x] 1.3 「刷新列表」重置计数、恢复轮询

## 2. 测试

- [x] 2.1 新增用例：到达上限后不再注册定时器、不再发请求，提示改为已停止
- [x] 2.2 新增用例：手动刷新后重新注册定时器，提示恢复
- [x] 2.3 既有轮询用例回归（全部终态停止、空列表不轮询、卸载后停止）

## 3. 验证

- [x] 3.1 `npx tsc --noEmit` 通过
- [x] 3.2 `npm run lint` 通过
- [x] 3.3 `npm test` 全量通过（54 文件 / 408 用例）
- [x] 3.4 CI 全绿（PR #99 已合入 dev，四项 CI success）
