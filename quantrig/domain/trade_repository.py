"""Backend-neutral trade persistence contract."""

from datetime import datetime
from typing import Protocol, TypedDict, runtime_checkable

from .models.order.order import Order
from .models.trade.trade import Trade
from .models.trade.trade_status import TradeStatus
from .repository import Repository


class TradeQuery(TypedDict, total=False):
    portfolio_id: int
    status: TradeStatus | str
    target_symbol: str
    trading_symbol: str
    order_id: int
    opened_at_gte: datetime


@runtime_checkable
class TradeRepository(Repository[Trade, TradeQuery], Protocol):
    def add_order_to_trade(self, trade: Trade, order: Order) -> Trade: ...
