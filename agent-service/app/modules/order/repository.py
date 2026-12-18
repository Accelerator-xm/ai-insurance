from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Order


class OrderRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_by_user(self, user_id: int) -> list[Order]:
        """查询用户所有订单"""
        result = await self.session.scalars(
            select(Order).where(Order.user_id == user_id).order_by(Order.created_at.desc())
        )
        return result.all()

    async def find(self, user_id: int, order_id: UUID, lock: bool = False) -> Order | None:
        """根据id查询用户订单"""
        stmt = select(Order).where(Order.user_id == user_id, Order.id == order_id)
        if lock:
            # 添加锁，对于要修改时，可复用查询操作
            # 悲观锁，防止多个事务修改同一笔订单
            stmt = stmt.with_for_update()
        return await self.session.scalar(stmt)

    async def find_by_key(self, key: str) -> Order | None:
        """根据幂等键查询用户订单"""
        return await self.session.scalar(select(Order).where(Order.idempotency_key == key))

    async def create(self, **values) -> Order | None:
        """
        创建订单, 使用insert, value传入条件
        允许并发可能导致冲突
        """
        # on_conflict_do_nothing() 唯一键冲突时拒绝插入，返回None
        return await self.session.scalar(
            insert(Order).values(**values).on_conflict_do_nothing().returning(Order)
        )
