"""深度学习模型：DNN / LSTM / CNN / Transformer。

对应 OpenSpec 变更 `add-model-suite` 任务 5.2；模型清单见该变更 design.md 的 D4。

**输入口径**（见该 design.md D4 注记）：深度模型统一作为**特征向量上的分类器**，
输入维度 = 14（或叠加语义特征后的维度），不直接吃代码 diff 文本。

**训练口径**（2026-10 修正，针对「深度模型 AUC 低于随机」问题）：

- **输入标准化**：14 维专家特征与 768 维语义向量量级差几个数量级（`LT` 上千、
  语义向量在 ±1 附近），不标准化时原始特征会把语义维度完全压制。这里在 `fit`
  时用训练集拟合 `StandardScaler` 并随模型一起序列化，预测时复用同一变换。
- **类别加权**：缺陷提交通常只占 5% 左右，`BCEWithLogitsLoss` 不设 `pos_weight`
  会让网络退化成「全报正常」。按负例/正例比给正例加权。
- **架构**：CNN 用多尺度卷积 + 全局最大池化；Transformer 去掉位置编码、
  改用可学习的 [CLS] 汇聚（特征没有先后顺序，位置编码只会引入噪声）。

各模型在 ``fit`` 时按数据推断输入维度，故构造时无需指定维度。
网络输出 logits，概率在 :meth:`predict_proba` 处统一取 sigmoid——数值上比
「网络内 sigmoid + BCELoss」更稳定。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, ClassVar

from app.models.model_run import ModelType
from app.offline.features import ALL_FEATURES
from app.offline.models import (
    DefectModel,
    EpochCallback,
    Features,
    Labels,
    as_features,
    as_labels,
    require,
)

if TYPE_CHECKING:  # pragma: no cover - 仅供类型检查，避免与 hyperparams 形成循环导入
    from app.offline.hyperparams import Hyperparams

SEED = 20261015
"""固定随机种子，保证同一份数据训练结果可复现。"""

EPOCHS = 30
"""训练轮数；样本量小，几十轮即可收敛，兼顾单测耗时（原 80 轮在 782 维上过一次约 1 分钟）。"""

LEARNING_RATE = 0.01
"""Adam 优化器学习率。"""

HIDDEN = 64
"""隐层维度（各类模型共用）。

原为 16：16 维隐层在 782 维输入上表达力不足，CNN 的全局最大池化尤其容易被压到
同一段分数，AUC 趋近随机；且训练页表单的默认值一直是 64，与实现不一致。
统一为 64 后，深度模型与 DNN 的口径一致（C6）。
"""

DNN_HIDDEN = 64
"""DNN 的隐层维度：16 维太窄，输出会退化成分段阶跃（概率只有 0 或 1）。"""

LABEL_SMOOTHING = 0.05
"""标签平滑强度：目标 0/1 映射为 0.05/0.95。

小样本、类别不平衡时，硬标签会把输出推向饱和，概率失去分辨力；
平滑后既能保留排序能力，也让「按分位数分级」不会退化成任意划分。
"""

BATCH_SIZE = 64
"""训练批大小。全批量时 782 个 token 的注意力矩阵是 O(批 × token²)，
1600 × 782² 约 8GB；改成分批后内存降到几百 MB，AUC 基本不变。"""

PREDICT_BATCH_SIZE = 64
"""推理批大小；长序列模型全批量推理同样会一次性占满内存。"""

DROPOUT = 0.1
"""Transformer 的 dropout 比例；原为 0（完全不正则化），小样本下容易过拟合。"""

CNN_DROPOUT = 0.3
"""CNN 的 dropout 比例：卷积层参数多，正则化强度略高。"""

SEMANTIC_GROUP_SIZE = 32
"""Transformer 里语义维度的分组大小：32 维用一次线性投影压成一个 token。

逐维当 token 时自注意力是 O(782²)，分组后 token 数降到约 39，计算量降约 400 倍；
用投影而不是均值池化，768 维信息不丢失。"""


def smooth_labels(target: Any, epsilon: float = LABEL_SMOOTHING) -> Any:
    """把硬标签 0/1 平滑为 ``epsilon`` / ``1 - epsilon``。

    纯函数，不依赖 torch：单测可直接用列表以外的任意支持算术运算的对象验证口径，
    训练循环里再传 tensor。
    """
    return target * (1.0 - 2.0 * epsilon) + epsilon


def positive_weight(target: Any, torch: Any) -> Any | None:
    """按「负例数 / 正例数」的**平方根**计算 `pos_weight`；没有正例时返回 None。

    用平方根而不是原始比值：原始比值在 5% 正例下约 19，会把输出推到 0/1 饱和，
    既让概率失去分辨力，也让「按分位数分级」退化成任意划分。取平方根后仍能纠正
    类别不平衡，但输出分布更平滑。单测可直接调用它验证方向。
    """
    positives = float(target.sum())
    total = float(target.numel())
    if positives <= 0:
        return None
    return torch.tensor(((total - positives) / positives) ** 0.5, dtype=torch.float32)


class _TorchModel(DefectModel):
    """基于 PyTorch 的实现基类：统一种子、标准化、加权损失、训练循环与概率输出。"""

    category: ClassVar[str] = "deep"

    def __init__(self, hyperparams: Hyperparams | None = None) -> None:
        super().__init__(hyperparams)
        self._network: Any = None
        self._scaler: Any = None
        self._history_dim = 0

    @property
    def epochs(self) -> int:
        """训练轮数；未显式指定时回落到模块常量。"""
        return int(self.hyperparams.get("epochs", EPOCHS))

    @property
    def learning_rate(self) -> float:
        """Adam 学习率；未显式指定时回落到模块常量。"""
        return float(self.hyperparams.get("learning_rate", LEARNING_RATE))

    @property
    def hidden(self) -> int:
        """隐层维度；未显式指定时回落到该模型的原有默认值。"""
        return int(self.hyperparams.get("hidden", self.default_hidden))

    default_hidden: ClassVar[int] = HIDDEN
    """该模型的隐层默认值；DNN 覆盖为 :data:`DNN_HIDDEN`。"""

    def _build_network(
        self, input_dim: int, torch: Any, *, hidden: int, history_dim: int = 0
    ) -> Any:
        """按输入维度与隐层宽度构造网络；由子类实现。"""
        raise NotImplementedError

    def _forward(self, network: Any, batch_x: Any, batch_h: Any) -> Any:
        """前向调用：默认只吃当前特征；需要时序上下文的模型覆盖它。"""
        return network(batch_x)

    def _prepare_history(self, history: Features, numpy: Any) -> Any:
        """把 (N, K*14) 的窗口按专家特征的均值/方差标准化为 (N, K, 14)。"""
        width = len(ALL_FEATURES)
        matrix = numpy.asarray(history, dtype=float)
        steps = max(1, int(matrix.shape[1] // width))
        reshaped = matrix.reshape(len(matrix) * steps, width)
        if self._scaler is not None:
            mean = self._scaler.mean_[:width]
            scale = self._scaler.scale_[:width]
            reshaped = (reshaped - mean) / scale
        return reshaped.reshape(len(matrix), steps, width)

    def _scores(self, matrix: Any, torch: Any, history: Any = None) -> list[float]:
        """分批前向：长序列模型全批量推理同样会爆内存。"""
        self._network.eval()
        outputs: list[float] = []
        with torch.no_grad():
            for start in range(0, len(matrix), PREDICT_BATCH_SIZE):
                batch = torch.as_tensor(
                    matrix[start : start + PREDICT_BATCH_SIZE], dtype=torch.float32
                )
                batch_h = (
                    history[start : start + PREDICT_BATCH_SIZE] if history is not None else None
                )
                logits = self._forward(self._network, batch, batch_h)
                outputs.extend(float(value) for value in torch.sigmoid(logits).view(-1))
        return outputs

    def fit(
        self,
        features: Features,
        labels: Labels,
        *,
        history: Features | None = None,
        on_epoch: EpochCallback | None = None,
    ) -> None:
        torch = require("torch")
        preprocessing = require("sklearn.preprocessing")
        metrics = require("sklearn.metrics")
        numpy = require("numpy")
        matrix = as_features(features)
        target = as_labels(labels)

        # 标准化只在训练集上拟合，随模型一起保存，预测时复用同一变换
        scaler = preprocessing.StandardScaler()
        scaled = scaler.fit_transform(matrix)
        self._scaler = scaler
        self._history_dim = len(history[0]) if history else 0

        torch.manual_seed(SEED)
        # 限制线程数：torch 默认吃满所有核心，训练期间会把整机拖卡
        torch.set_num_threads(min(2, torch.get_num_threads()))
        self._network = self._build_network(
            int(matrix.shape[1]), torch, hidden=self.hidden, history_dim=self._history_dim
        )

        # 时间顺序已在样本侧排好，切最后 20% 作内部验证集：验证 AUC 连续 3 次不升就停，
        # 并回滚到最优一轮——既省时间，也避免 80 轮把训练集背下来。
        split = max(1, int(len(scaled) * 0.8))
        train_x, val_x = scaled[:split], scaled[split:]
        train_y, val_y = target[:split], target[split:]
        has_val = (
            len(val_y) > 0 and len(set(train_y.tolist())) == 2 and len(set(val_y.tolist())) == 2
        )
        if not has_val:
            train_x, train_y, val_x = scaled, target, scaled[:0]

        history_matrix = (
            self._prepare_history(history, numpy) if history and self._history_dim else None
        )
        # 注意按 train_x 的实际长度切分：没有验证集时训练集是全量，不能再用 split
        train_h = history_matrix[: len(train_x)] if history_matrix is not None else None
        val_h = history_matrix[len(train_x) :] if history_matrix is not None and has_val else None

        optimizer = torch.optim.Adam(self._network.parameters(), lr=self.learning_rate)
        weight = positive_weight(torch.as_tensor(train_y, dtype=torch.float32), torch)
        criterion = torch.nn.BCEWithLogitsLoss(pos_weight=weight)

        history_tensor = (
            torch.as_tensor(train_h, dtype=torch.float32) if train_h is not None else None
        )
        val_tensor = torch.as_tensor(val_h, dtype=torch.float32) if val_h is not None else None

        # 分批训练：每轮打乱训练集后按 BATCH_SIZE 切块、逐块更新参数。
        # 全批量在 782 维上会因注意力矩阵直接吃掉 8GB 内存。
        generator = torch.Generator().manual_seed(SEED)
        best_auc = -1.0
        best_state = None
        stale = 0
        for epoch in range(self.epochs):
            self._network.train()
            order = torch.randperm(len(train_x), generator=generator).tolist()
            epoch_loss = 0.0
            steps = 0
            for start in range(0, len(order), BATCH_SIZE):
                index = order[start : start + BATCH_SIZE]
                batch_x = torch.as_tensor(train_x[index], dtype=torch.float32)
                # 标签平滑：目标 0/1 -> 0.05/0.95（口径集中在 smooth_labels）
                batch_y = smooth_labels(
                    torch.as_tensor(train_y[index], dtype=torch.float32).view(-1, 1)
                )
                batch_h = history_tensor[index] if history_tensor is not None else None
                optimizer.zero_grad()
                loss = criterion(self._forward(self._network, batch_x, batch_h), batch_y)
                loss.backward()
                optimizer.step()
                epoch_loss += float(loss.item())
                steps += 1

            auc: float | None = None
            if has_val:
                scores = self._scores(val_x, torch, val_tensor)
                auc = float(metrics.roc_auc_score(val_y, scores))
                if auc > best_auc + 1e-4:
                    best_auc = auc
                    best_state = {
                        key: value.clone() for key, value in self._network.state_dict().items()
                    }
                    stale = 0
                else:
                    stale += 1
            if on_epoch is not None:
                on_epoch(epoch + 1, epoch_loss / max(1, steps), auc)
            if stale >= 3:
                break
        if best_state is not None:
            self._network.load_state_dict(best_state)

    def predict_proba(self, features: Features, *, history: Features | None = None) -> list[float]:
        if self._network is None:
            raise RuntimeError(f"{self.name} 尚未训练，请先调用 fit")
        torch = require("torch")
        numpy = require("numpy")
        matrix = as_features(features)
        # 旧产物没有 scaler 字段：此时按原样输入，保持向后兼容
        if self._scaler is not None:
            matrix = self._scaler.transform(matrix)
        history_tensor = None
        if history is not None and getattr(self, "_history_dim", 0):
            history_tensor = torch.as_tensor(
                self._prepare_history(history, numpy), dtype=torch.float32
            )
        return self._scores(matrix, torch, history_tensor)


class DNNModel(_TorchModel):
    """全连接网络，用于捕捉特征的非线性组合。"""

    name: ClassVar[str] = ModelType.DNN.value
    default_hidden: ClassVar[int] = DNN_HIDDEN

    def _build_network(
        self, input_dim: int, torch: Any, *, hidden: int, history_dim: int = 0
    ) -> Any:
        from app.offline.torch_networks import DnnNetwork

        return DnnNetwork(input_dim, hidden)


class LSTMModel(_TorchModel):
    """LSTM：以「前 K 个提交的 14 维特征」为真实时间序列，融合当前提交特征后分类。

    没有提供时序上下文时退化为「把特征当序列」的原实现，保证旧调用与旧产物可用。
    """

    name: ClassVar[str] = ModelType.LSTM.value

    def _build_network(
        self, input_dim: int, torch: Any, *, hidden: int, history_dim: int = 0
    ) -> Any:
        from app.offline.torch_networks import LstmNetwork

        return LstmNetwork(input_dim, hidden, history_dim)

    def _forward(self, network: Any, batch_x: Any, batch_h: Any) -> Any:
        return network(batch_x, batch_h)


class CNNModel(_TorchModel):
    """多尺度一维卷积：在特征轴上并行用 3/7 两种核宽，再全局最大池化。"""

    name: ClassVar[str] = ModelType.CNN.value

    def _build_network(
        self, input_dim: int, torch: Any, *, hidden: int, history_dim: int = 0
    ) -> Any:
        from app.offline.torch_networks import CnnNetwork

        return CnnNetwork(hidden, CNN_DROPOUT)


class TransformerModel(_TorchModel):
    """自注意力：专家特征逐维成 token，语义维度分组投影成 token，用 [CLS] 汇聚。

    特征之间没有先后顺序，因此不加位置编码；语义向量各维本身没有独立语义，
    按固定组宽做共享线性投影，把 768 维压成 24 个 token，避免 782 个 token
    带来的 O(782²) 自注意力开销（见 reduce-transformer-tokens 的 D1）。
    """

    name: ClassVar[str] = ModelType.TRANSFORMER.value

    def _build_network(
        self, input_dim: int, torch: Any, *, hidden: int, history_dim: int = 0
    ) -> Any:
        from app.offline.torch_networks import TransformerNetwork

        return TransformerNetwork(input_dim, hidden, DROPOUT, SEMANTIC_GROUP_SIZE)


DEEP_MODELS: dict[str, type[DefectModel]] = {
    model.name: model for model in (DNNModel, LSTMModel, CNNModel, TransformerModel)
}
"""深度学习模型：类型标识 → 模型类。"""

MODELS = DEEP_MODELS
"""供 :func:`app.offline.models.default_registry` 统一汇总。"""
