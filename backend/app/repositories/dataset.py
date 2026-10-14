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

    def get_by_key(self, dataset_key: str) -> Dataset | None:
        """按数据集标识取登记记录。"""
        return self.session.scalar(select(Dataset).where(Dataset.dataset_key == dataset_key))

    def upsert(self, dataset: Dataset) -> Dataset:
        """按 dataset_key 幂等写入：重复导入复用既有登记，不新建行。"""
        existing = self.get_by_key(dataset.dataset_key)
        if existing is None:
            return self.add(dataset)
        self.merge_fields(existing, dataset, UPDATABLE_FIELDS)
        self.session.flush()
        return existing
