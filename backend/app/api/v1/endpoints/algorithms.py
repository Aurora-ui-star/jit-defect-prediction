"""B10 算法清单：训练页据此动态生成算法勾选与参数输入。"""

from __future__ import annotations

from fastapi import APIRouter

from app.core.errors import success
from app.services.algorithms import list_algorithms

router = APIRouter(tags=["algorithms"])


@router.get("/algorithms", summary="查询算法清单")
def get_algorithms() -> dict:
    """返回 8 种算法的名称、类别、可调参数与简介。"""
    algorithms = list_algorithms()
    return success(
        {
            "total": len(algorithms),
            "algorithms": [
                {
                    "key": item.key,
                    "name": item.name,
                    "category": item.category,
                    "description": item.description,
                    "params": [
                        {
                            "key": param.name,
                            "name": param.name,
                            "label": param.name,
                            "type": param.type,
                            "default": param.default,
                            "min": param.minimum,
                            "max": param.maximum,
                            "step": 1 if param.type == "int" else None,
                            "choices": None,
                        }
                        for param in item.params
                    ],
                }
                for item in algorithms
            ],
        }
    )


__all__ = ["router"]
