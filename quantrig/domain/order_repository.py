"""Backend-neutral contract for the core order repository operations."""

from typing import Protocol, TypedDict, runtime_checkable

from .models.order.order import Order
from .models.order.order_status import OrderStatus
from .repository import Repository


class OrderQuery(TypedDict, total=False):
    id: int
    status: OrderStatus | str
    order_by_created_at_asc: bool


@runtime_checkable
class OrderRepository(Repository[Order, OrderQuery], Protocol):
    """Core operations shared by SQL and in-memory order repositories.

    Results are newest first by default, with ascending business-field and
    ID tie-breakers. Backends may support additional query keys. Get, find,
    update and delete raise OperationalException when no order matches.
    """
