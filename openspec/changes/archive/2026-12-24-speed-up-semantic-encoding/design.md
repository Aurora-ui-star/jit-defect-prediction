## Context

CPU 上 CodeBERT 编码的瓶颈是 12 层 Transformer 的线性层矩阵乘。动态量化把权重压到
8 位整数，在 CPU 上有专门的加速路径；输入长度和批大小则直接决定总计算量。

## Decisions

### D1：动态量化而非常量量化
	orch.quantization.quantize_dynamic 不需要校准数据集，加载后一行即可，适合本场景；
Embedding/LayerNorm 不量化，避免精度破坏。

### D2：截断到 256
diff 超过 512 token 的部分本就会被截断丢失，256 已覆盖多数提交的有效改动；对超长
提交记入截断计数，与既有口径一致。

### D3：批大小 128
CPU 上更大的批能提升算子利用率；Transformer 编码是 O(批 × token²) 但此处 token 上限
只有 256，128 批的内存占用仍然很小。

## Risks / Trade-offs

- 量化与截断都会让语义向量发生小幅变化，需要重跑消融确认增益仍在（≥ +0.10）；
- 长 diff 的信息损失更多，极端长提交的向量质量可能下降。
