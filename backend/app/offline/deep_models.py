"""深度学习模型：DNN / LSTM / CNN / Transformer。

对应 OpenSpec 变更 `add-model-suite` 任务 5.2；模型清单见该变更 design.md 的 D4。

**输入口径**（见该 design.md D4 注记）：深度模型统一作为**特征向量上的分类器**，
输入维度 = 14（或叠加语义特征后的维度），不直接吃代码 diff 文本。因此：

- **DNN** —— 全连接网络，捕捉特征的非线性组合；
- **LSTM** —— 把特征向量视为「长度 = 特征维度、每步 1 维」的序列；
- **CNN** —— 在同一序列上做一维卷积；
- **Transformer** —— 先逐位投影到模型维度，再在特征序列上做自注意力。

各模型在 ``fit`` 时按数据推断输入维度，故构造时无需指定维度。
网络输出 logits，概率在 :meth:`predict_proba` 处统一取 sigmoid——数值上比
「网络内 sigmoid + BCELoss」更稳定。
"""

from __future__ import annotations

from typing import Any, ClassVar

from app.models.model_run import ModelType
from app.offline.models import DefectModel, Features, Labels, as_features, as_labels, require

SEED = 20261015
"""固定随机种子，保证同一份数据训练结果可复现。"""

EPOCHS = 80
"""训练轮数；样本量小，几十轮即可收敛，兼顾单测耗时。"""

LEARNING_RATE = 0.01
"""Adam 优化器学习率。"""

HIDDEN = 16
"""隐层维度（各类模型共用，样本规模不大取较小值）。"""


class _TorchModel(DefectModel):
    """基于 PyTorch 的实现基类：统一种子、训练循环与概率输出。"""

    category: ClassVar[str] = "deep"

    def __init__(self) -> None:
        self._network: Any = None

    def _build_network(self, input_dim: int, torch: Any) -> Any:
        """按输入维度构造网络；由子类实现。"""
        raise NotImplementedError

    def fit(self, features: Features, labels: Labels) -> None:
        torch = require("torch")
        matrix = as_features(features)
        target = as_labels(labels)

        torch.manual_seed(SEED)
        self._network = self._build_network(int(matrix.shape[1]), torch)

        optimizer = torch.optim.Adam(self._network.parameters(), lr=LEARNING_RATE)
        criterion = torch.nn.BCEWithLogitsLoss()
        inputs = torch.as_tensor(matrix, dtype=torch.float32)
        expected = torch.as_tensor(target, dtype=torch.float32).view(-1, 1)

        self._network.train()
        for _ in range(EPOCHS):
            optimizer.zero_grad()
            loss = criterion(self._network(inputs), expected)
            loss.backward()
            optimizer.step()

    def predict_proba(self, features: Features) -> list[float]:
        if self._network is None:
            raise RuntimeError(f"{self.name} 尚未训练，请先调用 fit")
        torch = require("torch")
        inputs = torch.as_tensor(as_features(features), dtype=torch.float32)
        self._network.eval()
        with torch.no_grad():
            logits = self._network(inputs)
        return [float(value) for value in torch.sigmoid(logits).view(-1)]


class DNNModel(_TorchModel):
    """全连接网络（torch.nn.Sequential），用于捕捉特征的非线性组合。"""

    name: ClassVar[str] = ModelType.DNN.value

    def _build_network(self, input_dim: int, torch: Any) -> Any:
        return torch.nn.Sequential(
            torch.nn.Linear(input_dim, HIDDEN),
            torch.nn.ReLU(),
            torch.nn.Linear(HIDDEN, HIDDEN),
            torch.nn.ReLU(),
            torch.nn.Linear(HIDDEN, 1),
        )


class LSTMModel(_TorchModel):
    """LSTM：把特征维度当作时间步，每步 1 维，取最后一步隐状态分类。"""

    name: ClassVar[str] = ModelType.LSTM.value

    def _build_network(self, input_dim: int, torch: Any) -> Any:
        # 网络定义需引用 torch，故在依赖已就绪的此处就地声明
        class _Network(torch.nn.Module):
            def __init__(self) -> None:
                super().__init__()
                self.sequence = torch.nn.LSTM(input_size=1, hidden_size=HIDDEN, batch_first=True)
                self.head = torch.nn.Linear(HIDDEN, 1)

            def forward(self, inputs: Any) -> Any:
                sequence = inputs.unsqueeze(-1)  # (B, D) -> (B, D, 1)
                _, (hidden, _) = self.sequence(sequence)
                return self.head(hidden[-1])  # (B, 1)

        return _Network()


class CNNModel(_TorchModel):
    """一维卷积（torch.nn.Conv1d）：在特征序列上提取局部组合模式。"""

    name: ClassVar[str] = ModelType.CNN.value

    def _build_network(self, input_dim: int, torch: Any) -> Any:
        class _Network(torch.nn.Module):
            def __init__(self) -> None:
                super().__init__()
                self.conv = torch.nn.Conv1d(1, HIDDEN, kernel_size=3, padding=1)
                self.pool = torch.nn.AdaptiveAvgPool1d(1)
                self.head = torch.nn.Linear(HIDDEN, 1)

            def forward(self, inputs: Any) -> Any:
                sequence = inputs.unsqueeze(1)  # (B, D) -> (B, 1, D)
                features = torch.relu(self.conv(sequence))
                pooled = self.pool(features).squeeze(-1)  # (B, HIDDEN)
                return self.head(pooled)  # (B, 1)

        return _Network()


class TransformerModel(_TorchModel):
    """自注意力（torch.nn.TransformerEncoder）：建模特征之间的依赖关系。"""

    name: ClassVar[str] = ModelType.TRANSFORMER.value

    def _build_network(self, input_dim: int, torch: Any) -> Any:
        class _Network(torch.nn.Module):
            def __init__(self) -> None:
                super().__init__()
                # 逐位投影：每个特征从 1 维升到 HIDDEN 维，作为序列的一步
                self.project = torch.nn.Linear(1, HIDDEN)
                layer = torch.nn.TransformerEncoderLayer(
                    d_model=HIDDEN,
                    nhead=2,
                    dim_feedforward=HIDDEN * 2,
                    dropout=0.0,
                    batch_first=True,
                )
                self.encoder = torch.nn.TransformerEncoder(layer, num_layers=1)
                self.head = torch.nn.Linear(HIDDEN, 1)

            def forward(self, inputs: Any) -> Any:
                sequence = self.project(inputs.unsqueeze(-1))  # (B, D, 1) -> (B, D, HIDDEN)
                encoded = self.encoder(sequence)
                return self.head(encoded.mean(dim=1))  # (B, 1)

        return _Network()


DEEP_MODELS: dict[str, type[DefectModel]] = {
    model.name: model for model in (DNNModel, LSTMModel, CNNModel, TransformerModel)
}
"""深度学习模型：类型标识 → 模型类。"""

MODELS = DEEP_MODELS
"""供 :func:`app.offline.models.default_registry` 统一汇总。"""
