## Context

Python 的 pickle 只按「模块名 + 类名」定位类。类定义在函数内部时，其 __qualname__
带函数作用域（如 _TorchModel._build_network.<locals>._Network），反序列化无法还原。

## Decisions

### D1：单独建模块，而不是在 deep_models 顶层导入 torch
deep_models 刻意不在导入期依赖 torch（CI 只装 .[dev]）。把网络类放到
	orch_networks.py，由 _build_network 在需要时导入，既满足 pickle 的模块级要求，
又保持「未装 torch 也能导入离线层」的约束。

### D2：网络类接收构造参数
隐藏层宽度、dropout、语义分组大小、历史窗口维度都通过构造参数传入，不在类里读全局常量，
便于单测直接构造。

## Risks / Trade-offs

- 新增一个模块，职责更分散；换来的是产物可序列化与更清晰的边界。
