from sqlalchemy import Column, Integer, String, ForeignKey
from sqlalchemy.orm import relationship

from quantrig.domain import PositionSnapshot
from quantrig.infrastructure.database import (
    SQLBaseModel, SqliteDecimal
)
from quantrig.infrastructure.models.model_extension \
    import SQLAlchemyModelExtension


class SQLPositionSnapshot(
    SQLBaseModel, PositionSnapshot, SQLAlchemyModelExtension
):
    __tablename__ = "position_snapshots"
    id = Column(Integer, primary_key=True, unique=True)
    symbol = Column(String)
    amount = Column(SqliteDecimal())
    cost = Column(SqliteDecimal())
    long_amount = Column(SqliteDecimal(), nullable=False, default=0)
    short_amount = Column(SqliteDecimal(), nullable=False, default=0)
    long_cost = Column(SqliteDecimal(), nullable=False, default=0)
    short_cost = Column(SqliteDecimal(), nullable=False, default=0)
    portfolio_snapshot_id = Column(
        Integer, ForeignKey('portfolio_snapshots.id')
    )
    portfolio_snapshot = relationship(
        "SQLPortfolioSnapshot", back_populates="position_snapshots"
    )
