"""Backend-neutral persistence contract for position snapshots."""

from typing import Protocol, TypedDict, runtime_checkable

from .models.position.position_snapshot import PositionSnapshot
from .repository import Repository


class PositionSnapshotQuery(TypedDict, total=False):
    portfolio_snapshot: int


@runtime_checkable
class PositionSnapshotRepository(
    Repository[PositionSnapshot, PositionSnapshotQuery], Protocol,
):
    """Store position snapshots and query by their portfolio snapshot ID."""
