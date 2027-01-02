"""Opt-in native-backed repository for position snapshots."""

from ....domain import PositionSnapshot
from ....domain.position_snapshot_repository import (
    PositionSnapshotQuery, PositionSnapshotRepository,
)
from ..in_memory_repository import NativeInMemoryRepository


class InMemoryPositionSnapshotRepository(
    NativeInMemoryRepository, PositionSnapshotRepository,
):
    """Store detached position snapshots indexed by portfolio snapshot ID."""

    model = PositionSnapshot
    filters = PositionSnapshotQuery.__annotations__
    index_field = 'portfolio_snapshot_id'
    not_found = 'Position snapshot not found'

    def _query(self, query_params):
        filters = super()._query(query_params)
        if 'portfolio_snapshot' in filters:
            filters[self.index_field] = filters.pop('portfolio_snapshot')
        return filters
