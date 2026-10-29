"""深度模型的网络结构（模块级定义，保证 pickle 能定位到类）。

`nn.Module` 的子类**必须定义在模块顶层**：`torch.save` 写出的是「模块名 + 类名 + 属性」，
若类定义在函数内部，反序列化时无法还原——这正是此前 cnn/lstm/transformer 训练成功却
无法保存产物、也无法登记为生效模型的原因。

本模块在顶层导入 torch，因此只能由 `deep_models._build_network` 按需导入，不参与包初始化；
未安装 torch 的环境仍可正常导入离线层其余部分。
"""

from __future__ import annotations

from typing import Any

import torch

from app.offline.features import ALL_FEATURES


class DnnNetwork(torch.nn.Module):
    """全连接网络：两层隐层 + 线性输出。"""

    def __init__(self, input_dim: int, hidden: int) -> None:
        super().__init__()
        self.layers = torch.nn.Sequential(
            torch.nn.Linear(input_dim, hidden),
            torch.nn.ReLU(),
            torch.nn.Linear(hidden, hidden),
            torch.nn.ReLU(),
            torch.nn.Linear(hidden, 1),
        )

    def forward(self, inputs: Any) -> Any:
        return self.layers(inputs)


class LstmNetwork(torch.nn.Module):
    """双输入 LSTM：历史窗口走序列层，当前特征并入分类头。

    `history_dim` 为 0 时退化为「把特征当序列」的原实现，兼容不带时序上下文的调用。
    """

    def __init__(self, input_dim: int, hidden: int, history_dim: int = 0) -> None:
        super().__init__()
        self.width = len(ALL_FEATURES)
        self.steps = int(history_dim // self.width) if history_dim else 0
        if self.steps:
            self.sequence = torch.nn.LSTM(
                input_size=self.width, hidden_size=hidden, batch_first=True
            )
            head_dim = hidden + input_dim
        else:
            self.sequence = torch.nn.LSTM(input_size=1, hidden_size=hidden, batch_first=True)
            head_dim = hidden
        self.head = torch.nn.Linear(head_dim, 1)

    def forward(self, current: Any, history: Any = None) -> Any:
        if self.steps:
            _, (hidden, _) = self.sequence(history)
            fused = torch.cat([hidden[-1], current], dim=-1)
        else:
            _, (hidden, _) = self.sequence(current.unsqueeze(-1))
            fused = hidden[-1]
        return self.head(fused)


class CnnNetwork(torch.nn.Module):
    """多尺度一维卷积：3/7 两种核宽并行，再全局最大池化。"""

    def __init__(self, hidden: int, dropout: float) -> None:
        super().__init__()
        self.conv_small = torch.nn.Conv1d(1, hidden, kernel_size=3, padding=1)
        self.conv_large = torch.nn.Conv1d(1, hidden, kernel_size=7, padding=3)
        self.pool = torch.nn.AdaptiveMaxPool1d(1)
        self.drop = torch.nn.Dropout(dropout)
        self.head = torch.nn.Linear(hidden * 2, 1)

    def forward(self, inputs: Any) -> Any:
        sequence = inputs.unsqueeze(1)  # (B, D) -> (B, 1, D)
        features = torch.cat(
            [
                torch.relu(self.conv_small(sequence)),
                torch.relu(self.conv_large(sequence)),
            ],
            dim=1,
        )
        pooled = self.pool(features).squeeze(-1)
        return self.head(self.drop(pooled))


class TransformerNetwork(torch.nn.Module):
    """自注意力：专家特征逐维成 token，语义维度分组投影成 token，用 [CLS] 汇聚。"""

    def __init__(
        self,
        input_dim: int,
        hidden: int,
        dropout: float,
        group_size: int,
        nhead: int = 2,
    ) -> None:
        super().__init__()
        self.expert = len(ALL_FEATURES)
        self.group_size = group_size
        semantic = max(0, input_dim - self.expert)
        self.groups = (semantic + group_size - 1) // group_size if semantic else 0
        self.project = torch.nn.Linear(1, hidden)
        if self.groups:
            self.semantic_proj = torch.nn.Linear(group_size, hidden)
        self.cls = torch.nn.Parameter(torch.zeros(1, 1, hidden))
        layer = torch.nn.TransformerEncoderLayer(
            d_model=hidden,
            nhead=nhead,
            dim_feedforward=hidden * 2,
            dropout=dropout,
            batch_first=True,
        )
        self.encoder = torch.nn.TransformerEncoder(layer, num_layers=1)
        self.head = torch.nn.Linear(hidden, 1)

    def forward(self, inputs: Any) -> Any:
        batch = inputs.size(0)
        expert_tokens = self.project(inputs[:, : self.expert].unsqueeze(-1))
        parts = [self.cls.expand(batch, -1, -1), expert_tokens]
        if self.groups:
            values = inputs[:, self.expert :]
            padding = self.groups * self.group_size - values.size(1)
            if padding:
                values = torch.nn.functional.pad(values, (0, padding))
            parts.append(self.semantic_proj(values.view(batch, self.groups, self.group_size)))
        encoded = self.encoder(torch.cat(parts, dim=1))
        return self.head(encoded[:, 0])  # (B, 1)
