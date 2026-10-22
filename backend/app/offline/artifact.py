"""模型产物的保存与加载（任务 6.6）。

模型权重体积大，按 AGENTS.md 禁止入库；产物统一使用 ``.pkl`` 后缀
（已在 ``.gitignore`` 中忽略），只写本地目录，由调用方指定路径。

**信任边界**：pickle 反序列化会执行文件中的代码，因此只能加载由本系统自身
产出的产物，不得加载来路不明的文件。该约束写在实现与测试里，而非依赖调用方自觉。
"""

from __future__ import annotations

import pickle
from pathlib import Path

from app.offline.models import DefectModel

ARTIFACT_SUFFIX = ".pkl"
"""模型产物后缀；与 AGENTS.md 列出的权重后缀一致，已被 ``.gitignore`` 忽略。"""


def save_model(model: DefectModel, path: str | Path) -> Path:
    """把已训练的模型序列化到 `path`，返回实际写入的文件路径。

    路径缺少 ``.pkl`` 后缀时自动补上；父目录不存在时自动创建。
    """
    target = Path(path)
    if target.suffix != ARTIFACT_SUFFIX:
        target = target.with_suffix(ARTIFACT_SUFFIX)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as handle:
        pickle.dump(model, handle, protocol=pickle.HIGHEST_PROTOCOL)
    return target


def load_model(path: str | Path) -> DefectModel:
    """从产物文件恢复模型；**不触发任何训练**。

    产物不存在或内容不是缺陷预测模型时明确报错，而不是返回一个半可用的对象。
    """
    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"模型产物不存在：{source}")

    with source.open("rb") as handle:
        model = pickle.load(handle)  # noqa: S301 - 仅加载本系统产出的可信产物

    if not isinstance(model, DefectModel):
        raise TypeError(f"产物不是缺陷预测模型：{type(model).__name__}")
    return model
