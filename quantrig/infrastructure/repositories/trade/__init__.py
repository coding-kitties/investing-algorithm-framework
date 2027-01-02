"""Infrastructure adapters for the domain trade repository."""

from .in_memory_trade_repository import InMemoryTradeRepository
from .sqllite_trade_repository import SQLTradeRepository

__all__ = ['InMemoryTradeRepository', 'SQLTradeRepository']
