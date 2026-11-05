"""B6 提交文件 diff：返回新增 / 删除 / 上下文行，供源码展示与行级高亮。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode, success
from app.db.session import get_db
from app.repositories import CommitRepo

router = APIRouter(tags=["commits"])

DbSession = Annotated[Session, Depends(get_db)]


@router.get("/commits/{commit_hash}/diff", summary="查询提交文件 diff")
def get_commit_diff(
    db: DbSession,
    commit_hash: Annotated[str, Path(min_length=1, max_length=40)],
    file: Annotated[str, Query(min_length=1, description="文件路径")],
    repository_id: Annotated[int | None, Query(ge=1)] = None,
) -> dict:
    """返回指定文件在该提交中的 diff 行。

    - 提交不存在 → COMMIT_NOT_FOUND
    - 文件不在本次变更内 → available=false 并说明原因，不报错
    - 旧数据没有 diff 记录 → available=false，提示重新分析
    """
    commit = CommitRepo(db).get_by_hash_any_repository(commit_hash, repository_id=repository_id)
    if commit is None:
        raise ApiError(ErrorCode.COMMIT_NOT_FOUND)

    diffs = commit.file_diffs or {}
    if not diffs:
        return success(
            {
                "commit_hash": commit.commit_hash,
                "file": file,
                "available": False,
                "reason": "该提交没有 diff 记录，请重新分析仓库后重试",
                "lines": [],
            }
        )
    if file not in diffs:
        return success(
            {
                "commit_hash": commit.commit_hash,
                "file": file,
                "available": False,
                "reason": "该文件不在本次提交的变更范围内",
                "lines": [],
            }
        )

    return success(
        {
            "commit_hash": commit.commit_hash,
            "file": file,
            "available": True,
            "reason": None,
            "lines": diffs[file],
        }
    )


__all__ = ["router"]
