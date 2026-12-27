"""Backend-neutral portfolio persistence contract."""

from typing import Protocol, TypedDict, runtime_checkable

from .models.portfolio.portfolio import Portfolio
from .repository import Repository


class PortfolioQuery(TypedDict, total=False):
    id: int
    market: str
    identifier: str
    position: int


@runtime_checkable
class PortfolioRepository(Repository[Portfolio, PortfolioQuery], Protocol):
    """Core operations for storing and querying portfolios."""
