"""Opt-in native-backed position repository for standalone backtests."""

from operator import ge, gt, le, lt

from investing_algorithm_framework.domain import OperationalException, Position
from investing_algorithm_framework.domain.position_repository import (
        PositionQuery, PositionRepository,
)
from ..in_memory_repository import NativeInMemoryRepository


class InMemoryPositionRepository(NativeInMemoryRepository, PositionRepository):
    """Index positions by portfolio and resolve orders via an adapter."""

    model = Position
    filters = PositionQuery.__annotations__
    index_field = 'portfolio_id'
    not_found = 'Position not found'
    _bounds = {
        'amount_gt': gt, 'amount_gte': ge, 'amount_lt': lt, 'amount_lte': le,
    }

    def __init__(self, orders=None):
        super().__init__()
        self._orders = orders

    def _query(self, query_params):
        filters = super()._query(query_params)
        if 'portfolio' in filters:
            filters['portfolio_id'] = filters.pop('portfolio')
        if 'order_id' in filters:
            if self._orders is None:
                raise ValueError('order_id requires an order repository')
            try:
                order = self._orders.get(filters.pop('order_id'))
                position_id = order.position_id
            except OperationalException:
                position_id = None
            requested_id = filters.get('id', position_id)
            if position_id is None or position_id != requested_id:
                filters['missing_order'] = True
            else:
                filters['id'] = position_id
        return filters

    def _matches(self, value, filters):
        for key, expected in filters.items():
            if key == 'missing_order':
                return False
            if key in self._bounds:
                if not self._bounds[key](value.amount, expected):
                    return False
            elif getattr(value, key) != expected:
                return False
        return True
