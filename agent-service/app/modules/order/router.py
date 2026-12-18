from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.schemas import ListResponse
from app.infra.database import get_session
from app.modules.auth.router import CurrentUser

from .schemas import OrderCreate, OrderResponse
from .service import OrderService

router = APIRouter(prefix="/api/v1/orders", tags=["订单模块"])


def get_service(session: AsyncSession = Depends(get_session)) -> OrderService:
    return OrderService(session)


@router.get("", response_model=ListResponse[OrderResponse])
async def list_orders(
    user_id: CurrentUser,
    service: OrderService = Depends(get_service),
):
    """获取订单列表"""
    orders = await service.list_orders(user_id)
    return ListResponse[OrderResponse](items=orders)


@router.post("", response_model=OrderResponse)
async def create_order(
    user_id: CurrentUser,
    request: OrderCreate,
    service: OrderService = Depends(get_service),
):
    """根据有效报价创建订单"""
    return await service.create(user_id, request)


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: UUID,
    user_id: CurrentUser,
    service: OrderService = Depends(get_service),
):
    """获取订单详情"""
    return await service.get_order(user_id, order_id)


@router.post("/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order(
    order_id: UUID,
    user_id: CurrentUser,
    service: OrderService = Depends(get_service),
):
    """取消待支付订单"""
    return await service.cancel(user_id, order_id)
