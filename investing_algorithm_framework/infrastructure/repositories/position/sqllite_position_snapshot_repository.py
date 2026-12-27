"""SQLAlchemy repository for position snapshots (SQLite by default)."""

from ....domain.position_snapshot_repository import PositionSnapshotRepository
from ...models import SQLPositionSnapshot
from ..repository import Repository as SQLAlchemyRepository


class SQLPositionSnapshotRepository(
    SQLAlchemyRepository, PositionSnapshotRepository,
):
    """Persist position snapshots through SQLAlchemy."""

    base_class = SQLPositionSnapshot
    DEFAULT_NOT_FOUND_MESSAGE = "Position snapshot not found"

    def _apply_query_params(self, db, query, query_params):
        snapshot_id = self.get_query_param("portfolio_snapshot", query_params)
        if snapshot_id is not None:
            query = query.filter_by(portfolio_snapshot_id=snapshot_id)
        return query
