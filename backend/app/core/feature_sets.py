"""特征集原子口径工具。

仓库配置里保存的是用户勾选值（可能同时包含多个特征集），计算与训练前需要把
`kamei14+semantic` 这样的组合展开为原子：`kamei14` 与 `semantic`，再按原子决定
要提取 / 使用哪些特征。
"""

from __future__ import annotations

from collections.abc import Iterable

KAMEI14 = "kamei14"
SEMANTIC = "semantic"
KAMEI14_SEMANTIC = "kamei14+semantic"

VALID_FEATURE_SETS: tuple[str, ...] = (KAMEI14, SEMANTIC, KAMEI14_SEMANTIC)


class UnknownFeatureSetError(ValueError):
    """特征集取值不在约定范围内。"""


def _items(values: Iterable[str] | str | None) -> list[str]:
    if values is None:
        return []
    if isinstance(values, str):
        return [values]
    return list(values)


def validate_feature_set(value: str) -> str:
    """校验单个特征集取值，非法时抛 `UnknownFeatureSetError`。"""
    if value not in VALID_FEATURE_SETS:
        allowed = "、".join(VALID_FEATURE_SETS)
        raise UnknownFeatureSetError(f"特征集只能是 {allowed}，收到 {value!r}")
    return value


def normalize_feature_sets(values: Iterable[str] | str | None) -> list[str]:
    """规范化用户勾选的特征集列表：去重保序，空列表回落到 kamei14。"""
    result: list[str] = []
    for value in _items(values):
        validate_feature_set(value)
        if value not in result:
            result.append(value)
    return result or [KAMEI14]


def atomic_feature_sets(values: Iterable[str] | str | None) -> list[str]:
    """把特征集列表展开为原子集合（`kamei14` / `semantic`），去重保序。

    组合特征集 `kamei14+semantic` 展开为两个原子。非法取值抛
    `UnknownFeatureSetError`。
    """
    result: list[str] = []
    for value in _items(values):
        validate_feature_set(value)
        atoms = (KAMEI14, SEMANTIC) if value == KAMEI14_SEMANTIC else (value,)
        for atom in atoms:
            if atom not in result:
                result.append(atom)
    return result


def needs_kamei(values: Iterable[str] | str | None) -> bool:
    """这组特征集是否需要提取 Kamei 14 维专家特征。"""
    return KAMEI14 in atomic_feature_sets(values)


def needs_semantic(values: Iterable[str] | str | None) -> bool:
    """这组特征集是否需要提取代码语义特征。"""
    return SEMANTIC in atomic_feature_sets(values)


def feature_set_from_atoms(atoms: Iterable[str] | str | None) -> str:
    """由已具备的原子集合推导存储用的特征集标识。"""
    present = set(_items(atoms))
    if {KAMEI14, SEMANTIC} <= present:
        return KAMEI14_SEMANTIC
    if SEMANTIC in present:
        return SEMANTIC
    return KAMEI14


def feature_set_allows(selected: Iterable[str] | str | None, requested: str) -> bool:
    """校验请求的特征集原子是否都在仓库已选特征集内。"""
    validate_feature_set(requested)
    requested_atoms = set(atomic_feature_sets(requested))
    selected_atoms = set(atomic_feature_sets(selected))
    return requested_atoms <= selected_atoms


def derivation_feature_set(values: Iterable[str] | str | None) -> str:
    """按仓库选择派生管线训练使用的特征集口径。

    只要仓库需要语义原子，就按「所选的专家 + 语义原子并集」派生：两个原子
    都需要时为 `kamei14+semantic`，只选语义时为 `semantic`，否则 `kamei14`。
    """
    atoms = set(atomic_feature_sets(values))
    if not atoms:
        return KAMEI14
    if KAMEI14 in atoms and SEMANTIC in atoms:
        return KAMEI14_SEMANTIC
    if SEMANTIC in atoms:
        return SEMANTIC
    return KAMEI14
