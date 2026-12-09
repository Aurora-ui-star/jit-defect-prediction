"""dataset 表的数据访问。唯一键为 dataset_key。"""

from __future__ import annotations

from sqlalchemy import select

from app.models.dataset import Dataset
from app.repositories.base import BaseRepo

UPDATABLE_FIELDS: tuple[str, ...] = (
    "name",
    "source_url",
    "label_scheme",
    "sample_count",
    "quality_note",
)


class DatasetRepo(BaseRepo[Dataset]):
    """公开数据集登记仓储。"""

    model = Dataset

    def get_by_key(self, dataset_key: str, owner_id: int | None = None) -> Dataset | None:
        """按 (owner_id, dataset_key) 取登记记录；内置数据集的 owner_id 为空。"""
        stmt = select(Dataset).where(Dataset.dataset_key == dataset_key)
        stmt = stmt.where(
            Dataset.owner_id.is_(None) if owner_id is None else Dataset.owner_id == owner_id
        )
        return self.session.scalar(stmt.order_by(Dataset.id))

    def upsert(self, dataset: Dataset) -> Dataset:
        """按 (owner_id, dataset_key) 幂等写入：重复导入复用既有登记，不新建行。"""
        existing = self.get_by_key(dataset.dataset_key, dataset.owner_id)
        if existing is None:
            return self.add(dataset)
        self.merge_fields(existing, dataset, UPDATABLE_FIELDS)
        self.session.flush()
        return existing
