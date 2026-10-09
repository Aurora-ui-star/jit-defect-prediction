"""声明式基类与跨数据库的整数类型。

MySQL 使用 BIGINT，SQLite（单元测试内存库）不支持
BIGINT 主键自增，故用 with_variant 退回 INTEGER。
"""

from sqlalchemy import BigInteger, Integer
from sqlalchemy.orm import DeclarativeBase

BigIntPK = BigInteger().with_variant(Integer, "sqlite")
BigIntFK = BigInteger().with_variant(Integer, "sqlite")


class Base(DeclarativeBase):
    """全部 ORM 模型的基类。"""
