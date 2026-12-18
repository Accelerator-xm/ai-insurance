import json
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ApplicationError
from app.modules.chat_thread.repository import ChatThreadRepository
from app.modules.pricing.service import PricingService

from .models import Order
from .repository import OrderRepository
from .schemas import OrderCreate


class OrderService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = OrderRepository(session)

    async def list_orders(self, user_id: int) -> list[Order]:
        """获取用户的订单列表"""
        return await self.repository.list_by_user(user_id)

    async def get_order(self, user_id: int, order_id: UUID, lock: bool = False) -> Order:
        """获取订单详情"""
        order = await self.repository.find(user_id, order_id, lock)
        if not order:
            raise ApplicationError(404, "ORDER_NOT_FOUND", "订单不存在")
        return order

    async def create(self, user_id: int, request: OrderCreate) -> Order:
        """
        创建订单
        使用服务端报价创建订单，相同幂等请求复用原订单
        """
        # 幂等性，用户创建订单但是网络延迟又点了一次，需要防止重复创建同一个订单
        # 使用幂等键，同一次逻辑操作，key保持不变
        key = request.idempotency_key
        # 两次请求使用同一个key，但是购买的产品不同，不能认为是一次网络重试
        # 生成请求指纹，相同的请求体完全一致说明请求一致
        payload = json.dumps(request.model_dump(mode="json"), sort_keys=True)
        # 生成哈希
        fingerprint = sha256(payload.encode()).hexdigest()

        # 查询已有订单
        async def existing_order() -> Order | None:
            order = await self.repository.find_by_key(key) if key else None
            if order and (order.user_id != user_id or order.idempotency_fingerprint != fingerprint):
                # 有订单和当前不同，这个幂等键不允许重复用
                raise ApplicationError(409, "IDEMPOTENCY_CONFLICT", "幂等键已用于其他请求")
            # 返回重复订单 or None
            return order

        async with self.session.begin():
            existing = await existing_order()
            if existing:
                # 存在重复订单，直接返回
                return existing
            
            if request.thread_id:
                # 校验会话是否属于当前用户
                await ChatThreadRepository(self.session).required_owner(user_id, request.thread_id)

            # 获取所有的报价详情，自带校验
            quotes = await PricingService(self.session).get_quotes(user_id, request.quote_ids)
            # 校验报价与产品是否对应
            for item, quote in zip(request.items, quotes, strict=False):
                if item.product_id is not None and item.product_id != quote.product_id:
                    raise ApplicationError(400, "QUOTE_MISMATCH", "订单项与报价产品不一致")

            # 创建订单
            order = await self.repository.create(
                user_id=user_id,
                thread_id=request.thread_id,
                order_number=f"ORD-{uuid4().hex.upper()}",
                confirmation_id=request.confirmation_id,
                idempotency_key=key,
                idempotency_fingerprint=fingerprint,
                quote_ids=request.quote_ids,
                # 用数据库的值防止前端修改
                total_premium=sum(quote.total_premium for quote in quotes),
                items=[
                    {**quote.result, "answers": quote.answers, "schema_version": quote.schema_version}
                    for quote in quotes
                ],
                recommendation_snapshot=request.recommendation_snapshot,
            )
            
            # 并发冲突后重新检查请求归属和内容
            if not order:
                order = await existing_order()
                if not order:
                    raise ApplicationError(409, "ORDER_CONFLICT", "确认编号已使用")
            return order

    async def cancel(self, user_id: int, order_id: UUID) -> Order:
        """取消待支付订单，重复取消直接返回原订单"""
        async with self.session.begin():
            # 查询订单
            order = await self.get_order(user_id, order_id, lock=True)
            if order.status not in ("pending_payment", "cancelled"):
                raise ApplicationError(409, "ORDER_NOT_CANCELLABLE", "只有待支付订单可取消")
            # 修改状态，不是直接删除记录
            order.status = "cancelled"
            return order
