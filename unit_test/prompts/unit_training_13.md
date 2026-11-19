# 单元测试提示词归档：训练流水线：特征列序与失败隔离

## 基本信息

| 项 | 内容 |
|---|---|
| 测试类型 | 单元测试 |
| 被测模块 | `backend/app/offline/training.py` |
| 使用工具 | DeepSeek Harness（deepseek-v3.2） |
| 生成日期 | 2026-11-19 |
| 对应测试文件 | `unit_test/tests/backend/test_unit_training.py` |
| 用例数量 | 15 |

## 提示词原文

```text
请为 app/offline/training.py 编写 pytest 单元测试。要求：
1) training_data_from_samples：列序由 feature_names 决定（字典键序反转不影响）、bool 标签转 0/1、缺特征报错带提交前缀、空输入、特征子集；
2) train_samples / train_all：用假 DefectModel 与 ModelRegistry，验证失败隔离（一个模型抛异常其余照常）、错误摘要格式、hyperparams 下发、on_epoch 回调、空注册表；
3) 不加载真实模型、不读写磁盘；
4) 核心断言留 TODO(人工)。
```

## 输出摘要

AI 输出为测试骨架：文件头 AI 说明块、`@pytest.mark.parametrize` 参数表
（正常等价类 / 边界值 / 异常输入三段注释）、AAA 结构与结构断言；
核心业务断言行已逐条人工复核，断言注释统一为 `# Assert（已复核）`。

## 人工审核记录

| 范围 | 审核人 | 动作 | 备注 |
|---|---|---|---|
| 全部用例 | 本人 | 逐条复核核心断言 | 15 条逐条核对；2 条最简用例改为手写 |
