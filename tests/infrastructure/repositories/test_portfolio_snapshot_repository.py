from datetime import datetime, timedelta, timezone
from unittest import TestCase

from investing_algorithm_framework.domain import (
    PositionSnapshot, portfolio_snapshot_repository as contract,
)
from investing_algorithm_framework.infrastructure.repositories import (
    SQLPortfolioSnapshotRepository as LegacyExport,
    portfolio,
    position,
    position_snapshot_repository as legacy_position_module,
)
from investing_algorithm_framework.infrastructure.repositories import (
    portfolio_snapshot_repository as legacy_module,
)
from tests.resources.test_base import TestBase


def assert_date_queries(test, repository):
    test.assertIsInstance(repository, contract.PortfolioSnapshotRepository)
    cutoff = datetime(2024, 1, 2, tzinfo=timezone.utc)
    before, exact, after = [
        repository.create(dict(
            portfolio_id='demo', trading_symbol='EUR',
            created_at=cutoff + timedelta(days=offset),
        )).id for offset in (-1, 0, 1)
    ]
    repository.create(dict(
        portfolio_id='other', trading_symbol='EUR', created_at=cutoff,
    ))
    for field, expected in (
        ('created_at', {exact}),
        ('created_at_gt', {after}),
        ('created_at_gte', {exact, after}),
        ('created_at_lt', {before}),
        ('created_at_lte', {before, exact}),
    ):
        with test.subTest(field=field):
            test.assertEqual({
                snapshot.id for snapshot in repository.get_all({
                    'portfolio_id': 'demo', field: cutoff,
                })
            }, expected)


class TestSQLSnapshots(TestBase):
    initialize = False

    def setUp(self):
        super().setUp()
        self.app.initialize_config()
        self.app.initialize_storage(remove_database_if_exists=True)

    def test_date_queries(self):
        adapter = portfolio.SQLPortfolioSnapshotRepository
        self.assertIs(legacy_module.SQLPortfolioSnapshotRepository, adapter)
        self.assertIs(LegacyExport, adapter)
        assert_date_queries(self, adapter())

    def test_position_snapshots_filter_by_portfolio_snapshot(self):
        adapter = position.SQLPositionSnapshotRepository
        self.assertIs(
            legacy_position_module.SQLPositionSnapshotRepository, adapter,
        )
        snapshots = portfolio.SQLPortfolioSnapshotRepository()
        positions = adapter()
        parent_ids = [snapshots.create(dict(
            portfolio_id='demo', trading_symbol='EUR',
            created_at=datetime(2024, 1, day, tzinfo=timezone.utc),
        )).id for day in (1, 2)]
        position_ids = [positions.create(dict(
            symbol='BTC', amount=1, cost=10, portfolio_snapshot_id=parent_id,
        )).id for parent_id in parent_ids]
        self.assertEqual([
            row.id for row in positions.get_all({
                'portfolio_snapshot': parent_ids[0],
            })
        ], position_ids[:1])


class TestNativePortfolioSnapshots(TestCase):
    def setUp(self):
        try:
            self.repository = (
                portfolio.InMemoryPortfolioSnapshotRepository()
            )
        except ImportError as exc:
            self.skipTest(str(exc))

    def test_date_queries(self):
        assert_date_queries(self, self.repository)

    def test_detached_nested_snapshots_and_portfolio_index(self):
        position = PositionSnapshot(symbol='BTC', amount=1, cost=10)
        snapshot = self.repository.create(dict(
            portfolio_id='demo', trading_symbol='EUR',
            created_at='2024-01-02T02:00:00+02:00',
            position_snapshots=[position], metadata={'tags': ['original']},
        ))
        position.amount = 3
        snapshot.metadata['tags'].append('changed')
        found = self.repository.find(dict(
            portfolio_id='demo', created_at=datetime(2024, 1, 2),
        ))
        self.assertEqual(found.id, snapshot.id)
        self.assertEqual(found.position_snapshots[0].amount, 1)
        self.assertEqual(found.metadata, {'tags': ['original']})
        self.repository.update(snapshot.id, {'portfolio_id': 'other'})
        self.assertFalse(self.repository.exists({'portfolio_id': 'demo'}))
        self.assertEqual(self.repository.count({'portfolio_id': 'other'}), 1)
        self.repository.delete(snapshot.id)
        self.assertEqual(self.repository.count(), 0)
