from investing_algorithm_framework.domain import OrderStatus, OrderType, \
    OrderSide
from investing_algorithm_framework.domain.order_repository import \
    OrderRepository
from investing_algorithm_framework.infrastructure.models import SQLOrder, \
    SQLPosition, SQLPortfolio
from ..repository import Repository as SQLAlchemyRepository


class SQLOrderRepository(SQLAlchemyRepository, OrderRepository):
    base_class = SQLOrder
    DEFAULT_NOT_FOUND_MESSAGE = "The requested order was not found"

    def _apply_query_params(self, db, query, query_params):
        id_query_param = self.get_query_param("id", query_params)
        external_id_query_param = self.get_query_param(
            "external_id", query_params
        )
        portfolio_query_param = self.get_query_param(
            "portfolio_id", query_params
        )
        side_query_param = self.get_query_param("order_side", query_params)
        type_query_param = self.get_query_param("order_type", query_params)
        status_query_param = self.get_query_param("status", query_params)
        price_query_param = self.get_query_param("price", query_params)
        amount_query_param = self.get_query_param("amount", query_params)
        position_query_param = self.get_query_param(
            "position", query_params, many=True
        )
        target_symbol_query_param = self.get_query_param(
            "target_symbol", query_params
        )
        trading_symbol_query_param = self.get_query_param(
            "trading_symbol", query_params
        )
        order_by_created_at_asc = self.get_query_param(
            "order_by_created_at_asc", query_params
        )

        if id_query_param:
            query = query.filter_by(id=id_query_param)

        if portfolio_query_param is not None:
            portfolio = db.query(SQLPortfolio).filter_by(
                id=portfolio_query_param
            ).first()

            if portfolio:
                positions = db.query(SQLPosition).filter_by(
                    portfolio_id=portfolio.id
                ).all()
                position_ids = [p.id for p in positions]
                query = query.filter(SQLOrder.position_id.in_(position_ids))
            else:
                query = query.filter_by(id=None)

        if external_id_query_param:
            query = query.filter_by(external_id=external_id_query_param)

        if side_query_param:
            order_side = OrderSide.from_value(side_query_param)
            query = query.filter_by(order_side=order_side.value)

        if type_query_param:
            order_type = OrderType.from_value(type_query_param)
            query = query.filter_by(order_type=order_type.value)

        if status_query_param:
            status = OrderStatus.from_value(status_query_param)
            query = query.filter_by(status=status.value)

        if price_query_param:
            query = query.filter(SQLOrder.price == price_query_param)

        if amount_query_param:
            query = query.filter_by(amount=amount_query_param)

        if position_query_param:
            query = query.filter(SQLOrder.position_id.in_(
                position_query_param)
            )

        if target_symbol_query_param:
            query = query.filter(
                SQLOrder.target_symbol == target_symbol_query_param
            )

        if trading_symbol_query_param:
            query = query.filter(
                SQLOrder.trading_symbol == trading_symbol_query_param
            )

        created_after = self.get_query_param('created_at_gt', query_params)
        if created_after is not None:
            query = query.filter(SQLOrder.created_at > created_after)

        if order_by_created_at_asc:
            query = query.order_by(SQLOrder.created_at.asc())
        else:
            query = query.order_by(SQLOrder.created_at.desc())

        query = query.order_by(
            SQLOrder.target_symbol,
            SQLOrder.trading_symbol,
            SQLOrder.strategy_id,
            SQLOrder.order_side,
            SQLOrder.order_type,
            SQLOrder.price,
            SQLOrder.amount,
            SQLOrder.id,
        )

        return query
