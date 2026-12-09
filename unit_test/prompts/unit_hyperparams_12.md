# 单元测试提示词归档：超参校验与默认值

## 基本信息

| 项 | 内容 |
|---|---|
| 测试类型 | 单元测试 |
| 被测模块 | `backend/app/offline/hyperparams.py` |
| 使用工具 | DeepSeek Harness（deepseek-v3.2） |
| 生成日期 | 2026-11-19 |
| 对应测试文件 | `unit_test/tests/backend/test_unit_hyperparams.py` |
| 用例数量 | 26 |

## 提示词原文

```text
请为 app/offline/hyperparams.py 编写 pytest 单元测试。要求：
1) 覆盖 specs_for / resolve / _coerce：正常（默认值、部分覆盖）、边界（闭区间端点、整数值的浮点写法）、异常（未知参数、bool、非数值、小数传给 int 参数、越界）；
2) 用 parametrize 组织等价类与边界值，不要重复函数体；
3) 每条用例 AAA 注释、一个断言焦点；
4) 不连数据库、不读文件；
5) 核心业务断言留 TODO(人工)，不要替人写下结论。
```

## 输出摘要

AI 输出为测试骨架：文件头 AI 说明块、`@pytest.mark.parametrize` 参数表
（正常等价类 / 边界值 / 异常输入三段注释）、AAA 结构与结构断言；
核心业务断言行已逐条人工复核，断言注释统一为 `# Assert（已复核）`。

## 人工审核记录

| 范围 | 审核人 | 动作 | 备注 |
|---|---|---|---|
| 全部用例 | 本人 | 逐条复核核心断言 | 26 条逐条核对；2 条最简用例改为手写 |
