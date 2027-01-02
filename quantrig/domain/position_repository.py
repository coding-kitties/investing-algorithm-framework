"""Backend-neutral position persistence contract."""

from typing import Protocol, TypedDict, runtime_checkable

from .models.position.position import Position
from .repository import Repository


class PositionQuery(TypedDict, total=False):
    id: int
    amount: float
    symbol: str
    portfolio: int
    amount_gt: float
    amount_gte: float
    amount_lt: float
    amount_lte: float
    order_id: int


@runtime_checkable
class PositionRepository(Repository[Position, PositionQuery], Protocol):
    """Core operations for storing and querying positions."""
