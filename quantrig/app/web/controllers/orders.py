import logging

from dependency_injector.wiring import inject, Provide
from fastapi import APIRouter, Depends, Request
from werkzeug.datastructures import MultiDict

from quantrig.app.web.responses import create_response
from quantrig.app.web.schemas import OrderSerializer
from quantrig.dependency_container import \
    DependencyContainer

logger = logging.getLogger("quantrig")

router = APIRouter()


@router.get("/api/orders")
@inject
def list_orders(
    request: Request,
    order_service=Depends(Provide[DependencyContainer.order_service]),
):
    orders = order_service.get_all(
        MultiDict(request.query_params.multi_items())
    )
    return create_response(orders, OrderSerializer())
