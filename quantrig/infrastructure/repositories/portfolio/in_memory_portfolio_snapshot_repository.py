"""Opt-in native-backed repository for portfolio snapshots."""

from datetime import timezone
from operator import eq, ge, gt, le, lt

from ....domain import PortfolioSnapshot
from ....domain.datetime_parsing import parse_datetime
from ....domain.portfolio_snapshot_repository import (
    PortfolioSnapshotQuery, PortfolioSnapshotRepository,
)
from ..in_memory_repository import NativeInMemoryRepository


class InMemoryPortfolioSnapshotRepository(
    NativeInMemoryRepository, PortfolioSnapshotRepository,
):
    """Index detached snapshots by portfolio ID without persisting them."""

    model = PortfolioSnapshot
    filters = PortfolioSnapshotQuery.__annotations__
    index_field = 'portfolio_id'
    not_found = 'Portfolio snapshot not found'
    _time_filters = {
        'created_at': eq, 'created_at_gt': gt, 'created_at_gte': ge,
        'created_at_lt': lt, 'created_at_lte': le,
    }

    @staticmethod
    def _utc(value):
        date = parse_datetime(value)
        if date.tzinfo is None:
            return date.replace(tzinfo=timezone.utc)
        return date.astimezone(timezone.utc)

    def create(self, data, save=True):
        return super().create(self._normalize(dict(data)), save=save)

    def _normalize(self, fields):
        for key in self._time_filters.keys() & fields.keys():
            if fields[key] is not None:
                fields[key] = self._utc(fields[key])
        return fields

    def _matches(self, value, filters):
        for key, expected in filters.items():
            if key == 'portfolio_id':
                if str(value.portfolio_id) != str(expected):
                    return False
            elif not self._time_filters[key](value.created_at, expected):
                return False
        return True
