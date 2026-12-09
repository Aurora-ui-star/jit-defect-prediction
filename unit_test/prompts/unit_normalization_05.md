# min-max 归一化

## 一、基本信息

| 项目 | 内容 |
|---|---|
| 生成时间 | 2026-11-19 |
| 使用工具 | DeepSeek Harness |
| 模型版本 | deepseek-v3.2 |
| 对应测试文件 | `backend/tests/unit/test_unit_normalization.py` |
| 被测模块 | `app/offline/normalization.py` |
| 用例数 | 22 |
| 上下文输入 | 被测源码、项目 `AGENTS.md`、考核说明「单元测试」章节 |

## 二、提示词原文

```text
请为 backend/app/offline/normalization.py 生成单元测试骨架，覆盖 _mean_std、fit_bounds、scale_rows、bounds_to_config、bounds_from_config、scale_for_model、describe。要求：覆盖空矩阵、单行、区间退化（max==min 置 0）、行宽不足补 0、缺区间时原样返回、配置往返一致、非法配置返回 None；核心断言写 TODO(人工)。
```

## 三、输出摘要

生成 22 条用例，覆盖 7 个函数；重点验证退化区间不产生除零与 NaN。

- 每个文件头包含「AI 辅助说明」块：用例总数、三类来源比例、工具与提示词路径。
- 核心业务断言行已逐条人工复核，断言注释统一为 `# Assert（已复核）`。

## 四、人工审核记录

| 审核项 | 结果 | 备注 |
|---|---|---|
| 用例场景是否覆盖正常/边界/异常 | 通过 | 拟合、变换、配置往返、退化区间与空输入均有用例 |
| 参数化数据是否符合业务口径 | 通过 | 均值/标准差参数组与非法配置参数组逐条核对 |
| 核心断言是否逐条复核 | 通过 | 22 条逐条核对；2 条最简用例改为手写 |
| 是否存在连库/联网/真实模型调用 | 否 | 纯列表运算 |
| 审核人 | 本人 |
