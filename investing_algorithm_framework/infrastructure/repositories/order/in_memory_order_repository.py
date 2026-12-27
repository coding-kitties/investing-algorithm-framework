"""Opt-in Rust-backed order storage for backtests, with no persistence."""

from copy import deepcopy
from datetime import timezone

from investing_algorithm_framework.domain import (
        OperationalException, Order, OrderSide, OrderStatus, OrderType,
)
from .order_repository import OrderRepository


class InMemoryOrderRepository(OrderRepository):
    """Store detached domain orders in a run-local native index.

    This supports the shared order query, not SQL-specific filters. There is
    no persistence or history spilling. Construct one instance per backtest.
    """

    DEFAULT_NOT_FOUND_MESSAGE = 'The requested order was not found'
    _MAX_ID = (1 << 64) - 1

    def __init__(self):
        """

        """
        try:
            from iaf_confluence_native import InMemoryOrderStore
        except ImportError as exc:
            raise ImportError(
                'InMemoryOrderRepository requires a native build with '
                'InMemoryOrderStore support. Please make sure you '
                'have installed the native build correctly.'
            ) from exc
        self._store = InMemoryOrderStore()
        self._next_id = 1

    @classmethod
    def _validate_id(cls, order_id):
        if type(order_id) is not int or not 1 <= order_id <= cls._MAX_ID:
            raise ValueError('Order ID must be a positive unsigned 64-bit int')

    def _get(self, order_id):
        self._validate_id(order_id)
        order = self._store.get(order_id)
        if order is None:
            raise OperationalException(self.DEFAULT_NOT_FOUND_MESSAGE)
        return order

    def create(self, data, save=True):
        order = Order(**deepcopy(data))
        if not save:
            return order
        if order.id is None:
            order.id = self._next_id
        self._validate_id(order.id)
        if self._store.get(order.id) is not None:
            raise OperationalException(f'Order {order.id} already exists')
        result = deepcopy(order)
        self._store.put(order.id, order.status, order)
        self._next_id = max(self._next_id, order.id + 1)
        return result

    def get(self, object_id):
        return deepcopy(self._get(object_id))

    def update(self, object_id, data):
        if 'id' in data:
            raise ValueError('Order ID cannot be updated')
        order = deepcopy(self._get(object_id))
        changes = deepcopy(data)
        for field, enum in (('status', OrderStatus), ('order_side', OrderSide),
                            ('order_type', OrderType)):
            if changes.get(field) is not None:
                changes[field] = enum.from_value(changes[field]).value
        order.update(changes)
        result = deepcopy(order)
        self._store.put(object_id, order.status, order)
        return result

    def delete(self, object_id):
        order = deepcopy(self._get(object_id))
        self._store.remove(object_id)
        return order

    def _query(self, query_params):
        params = {} if query_params is None else query_params
        unsupported = set(params) - {'id', 'status', 'order_by_created_at_asc'}
        if unsupported:
            raise ValueError(f'Unsupported order filters: {
                             sorted(unsupported)}')
        order_id = params.get('id')
        status = params.get('status')
        if status is not None:
            status = OrderStatus.from_value(status).value
        if order_id is None:
            return status, None, False
        self._validate_id(order_id)
        order = self._store.get(order_id)
        if order is not None and status is not None and order.status != status:
            order = None
        return status, order, True

    @staticmethod
    def _business_key(order):
        return tuple((value is not None, value) for value in (
                order.target_symbol, order.trading_symbol, order.strategy_id,
                order.order_side, order.order_type, order.price, order.amount,
                order.id,
        ))

    @staticmethod
    def _created_at_key(order):
        date = order.created_at
        if date is not None and date.tzinfo is None:
            date = date.replace(tzinfo=timezone.utc)
        return date is not None, date

    def _select(self, query_params):
        status, order, by_id = self._query(query_params)
        if by_id:
            return [] if order is None else [order]
        orders = self._store.select(status)
        if len(orders) > 1:
            orders.sort(key=self._business_key)
            orders.sort(key=self._created_at_key, reverse=not (
                    query_params and query_params.get(
                        'order_by_created_at_asc')
            ))
        return orders

    def get_all(self, query_params=None):
        return [deepcopy(order) for order in self._select(query_params)]

    def find(self, query_params):
        if not query_params:
            raise OperationalException('Find requires query parameters')
        orders = self._select(query_params)
        if not orders:
            raise OperationalException(self.DEFAULT_NOT_FOUND_MESSAGE)
        return deepcopy(orders[0])

    def count(self, query_params=None):
        status, order, by_id = self._query(query_params)
        return int(order is not None) if by_id else self._store.count(status)

    def exists(self, query_params):
        return self.count(query_params) > 0
