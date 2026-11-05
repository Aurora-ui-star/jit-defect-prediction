## 1. 数据层

- [ ] 1.1 新增 `cleaning_run` 表（repository_id、steps JSON、before/after 计数、executed_at），验证：迁移正反向可执行，同一仓库多次清洗各留一条记录
- [ ] 1.2 `feature_vector` 增加 `is_duplicate` / `is_excluded` 标记位，验证：迁移后既有行默认 false，预测与训练查询只读未被排除的样本

## 2. 领域与服务

- [x] 2.1 实现样本分页查询（按 feature_set 过滤、labeled_only 过滤、label 保留 null），验证：单测覆盖「未标注样本 label 为 null 而非 false」
- [ ] 2.2 实现样本统计（total/labeled/defects/positive_rate/duplicates/missing/inconsistent），验证：单测断言 labeled=0 时 positive_rate 为 null
- [ ] 2.3 实现重复样本检测（14 维特征完全相同），验证：单测断言特征相同判重、有一项不同不判重
- [ ] 2.4 实现按所选步骤执行清洗并写 `cleaning_run`，验证：单测覆盖只勾一项时不改动未勾项对应的数据
- [ ] 2.5 实现特征分布分桶（before 用等频分位点、after 复用同一组边界），验证：单测断言两次返回的 from/to 完全一致
- [x] 2.6 实现 SZZ 溯源查询（修复提交清单 + 缺陷类型），验证：单测覆盖有链路、无标签、标签为 false 三种情形
- [x] 2.7 实现按年/月标签分布，验证：单测断言无已标注样本的期间 positive_rate 为 null
- [x] 2.8 实现变更 diff 查询（行号、行类型、行内容、in_change 标志），验证：单测覆盖文件在变更内、不在变更内、提交不存在

## 3. 接口与在线服务

- [x] 3.1 实现 `GET /repositories/{id}/samples`，验证：接口测试覆盖分页、feature_set 过滤、labeled_only、仓库不存在
- [x] 3.2 实现 `GET /repositories/{id}/sample-stats`，验证：接口测试断言四个计数与库内一致
- [ ] 3.3 实现 `GET /repositories/{id}/feature-distribution`，验证：接口测试覆盖 before/after、未清洗时 after 返回 available=false
- [x] 3.4 实现 `GET /commits/{hash}/szz`，验证：接口测试覆盖有链路、无链路、提交不存在
- [x] 3.5 实现 `GET /repositories/{id}/label-stats`，验证：接口测试断言年份升序、空年 positive_rate 为 null
- [x] 3.6 实现 `GET /commits/{hash}/diff`，验证：接口测试覆盖 in_change 真/假、提交不存在
- [ ] 3.7 实现 `POST /repositories/{id}/clean`（只执行所选步骤、写 cleaning_run），验证：接口测试覆盖只勾一项、步骤为空返回参数错误、仓库不存在
- [ ] 3.8 在错误码表登记本变更新增的两个错误码（CLEANING_OPTION_INVALID 400、FEATURE_UNKNOWN 400），验证：错误码总数同步到文档

## 4. 前端数据层

- [x] 4.1 新建 `frontend/src/api/samples.ts`，按 `design.md` 的契约定义全部类型与请求函数，验证：类型与服务端字段逐一对应，无 `any`
- [x] 4.2 特征键复用既有 `FEATURE_META`，验证：`features.test.ts` 仍通过，条目数与顺序未变

## 5. 前端数据集页

- [x] 5.1 页面骨架：仓库下拉 + 特征集下拉，未选仓库时不发查询，验证：前端用例断言未选仓库无 fetch 调用
- [x] 5.2 四个统计数字（全部 / 已标注 / 缺陷 / 正例率），验证：前端用例断言 labeled=0 时正例率显示「—」而不是 0%
- [x] 5.3 样本表格：哈希 / 作者 / 时间 / 标签，可展开看 14 维特征，验证：前端用例断言未标注样本显示「未标注」而不是「非缺陷」
- [x] 5.4 清洗区：三个步骤勾选 + 执行 + 前后计数对比，验证：user-event 勾选后提交的步骤与勾选一致
- [x] 5.5 特征分布对比图：同一横轴并列展示清洗前后（SVG 手绘，不引 ECharts），验证：前端用例断言两组柱子使用同一组桶边界
- [x] 5.6 标注溯源区块：修复提交链路 + 缺陷类型，验证：前端用例断言无链路时显示「无溯源链路」
- [x] 5.7 按年正例率折线（SVG），无标注年份显示断点，验证：前端用例断言该年份不画成 0
- [ ] 5.8 数据集导入入口迁到本页，仓库管理页移除该卡片，验证：仓库页不再渲染导入卡片（⚠️ 前置：`DatasetImportCard` 在 PR #44 上，未合并前无法引用）

## 6. 文档与规格一致性

- [ ] 6.1 同步《产品设计文档》：接口清单 12 → 19（新增 2.16~2.22）、表数 +1、错误码 +2
- [ ] 6.2 同步 `docs/README.md` 的版本说明，验证：文中不再出现「12 个接口」的旧表述
- [ ] 6.3 统一标签列名口径：分工文档与设计文档统一为 `is_buggy`（与代码 `label_column` 一致）

## 10. 系统级测试与验证

- [ ] 10.1 手工走查：用一个已分析仓库走完「选仓库 → 看统计 → 翻页 → 展开特征 → 勾选清洗 → 看前后对比」全流程，验证：输出走查记录
- [ ] 10.2 手工走查：未产生样本的仓库给出明确提示，验证：走查记录中可见该提示
- [ ] 10.3 测试报告如实说明「重复样本」与「不一致标注」的判定口径及其局限，验证：报告中可见该说明
