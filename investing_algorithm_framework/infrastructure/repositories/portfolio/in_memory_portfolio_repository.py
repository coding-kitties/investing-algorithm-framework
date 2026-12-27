"""Opt-in native-backed portfolio repository for standalone backtests."""

from investing_algorithm_framework.domain import (
    OperationalException, Portfolio,
)
from investing_algorithm_framework.domain.portfolio_repository import (
        PortfolioQuery, PortfolioRepository,
)
from ..in_memory_repository import NativeInMemoryRepository


class InMemoryPortfolioRepository(
    NativeInMemoryRepository, PortfolioRepository,
):
    """Index portfolios by market; resolve position filters via an adapter."""

    model = Portfolio
    filters = PortfolioQuery.__annotations__
    index_field = 'market'
    not_found = 'Portfolio not found'

    def __init__(self, positions=None):
        super().__init__()
        self._positions = positions

    def _normalize(self, fields):
        if fields.get('market') is not None:
            fields['market'] = fields['market'].upper()
        return fields

    def _query(self, query_params):
        filters = super()._query(query_params)
        if 'identifier' in filters:
            filters['identifier'] = filters['identifier'].upper()
        if 'position' in filters:
            if self._positions is None:
                raise ValueError('position requires a position repository')
            try:
                position = self._positions.get(filters.pop('position'))
                portfolio_id = position.portfolio_id
            except OperationalException:
                portfolio_id = None
            requested_id = filters.get('id', portfolio_id)
            if portfolio_id is None or portfolio_id != requested_id:
                filters['missing_position'] = True
            else:
                filters['id'] = portfolio_id
        return filters

    def _matches(self, value, filters):
        if 'missing_position' in filters:
            return False
        for key, expected in filters.items():
            actual = getattr(value, key)
            if key == 'identifier' and actual is not None:
                actual = actual.upper()
            if actual != expected:
                return False
        return True
