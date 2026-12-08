# 单元测试提示词归档：公开数据集解析与注册表

## 基本信息

| 项 | 内容 |
|---|---|
| 测试类型 | 单元测试 |
| 被测模块 | `backend/app/offline/datasets.py` |
| 使用工具 | DeepSeek Harness（deepseek-v3.2） |
| 生成日期 | 2026-11-19 |
| 对应测试文件 | `unit_test/tests/backend/test_unit_datasets.py` |
| 用例数量 | 28 |

## 提示词原文

```text
请为 app/offline/datasets.py 编写 pytest 单元测试。要求：
1) detect_layout：Kamei 原始列名、本项目导出列名、表头空格、缺提交列、缺标签列；
2) parse_commit_date：5 种格式与空值/非法值；
3) CsvDatasetLoader：去重计数、标签非法丢弃、特征与时间解析、clean=False、缺列报错、清洗后为空报错、文件不存在；
4) 注册表：注册/取回、未知 key 报 DATASET_NOT_FOUND、同 key 覆盖；
5) 只使用测试自己写入的临时 CSV，不读仓库真实数据集、不连数据库；
6) 核心断言留 TODO(人工)。
```

## 输出摘要

AI 输出为测试骨架：文件头 AI 说明块、`@pytest.mark.parametrize` 参数表
（正常等价类 / 边界值 / 异常输入三段注释）、AAA 结构与结构断言；
核心业务断言行已逐条人工复核，断言注释统一为 `# Assert（已复核）`。

## 人工审核记录

| 范围 | 审核人 | 动作 | 备注 |
|---|---|---|---|
| 全部用例 | 本人 | 逐条复核核心断言 | 28 条逐条核对；2 条最简用例改为手写 |
