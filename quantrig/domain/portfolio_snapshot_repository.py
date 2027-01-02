"""Backend-neutral persistence contract for portfolio snapshots."""

from datetime import datetime
from typing import Protocol, TypedDict, runtime_checkable

from .models.portfolio.portfolio_snapshot import PortfolioSnapshot
from .repository import Repository


class PortfolioSnapshotQuery(TypedDict, total=False):
    portfolio_id: str | int
    created_at: datetime
    created_at_gt: datetime
    created_at_gte: datetime
    created_at_lt: datetime
    created_at_lte: datetime


@runtime_checkable
class PortfolioSnapshotRepository(
    Repository[PortfolioSnapshot, PortfolioSnapshotQuery], Protocol,
):
    """Store snapshots and query by portfolio and capture time."""
