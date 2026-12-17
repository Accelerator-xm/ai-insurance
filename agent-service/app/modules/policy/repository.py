from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Policy


class PolicyRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    def add_policy(self, policy: Policy) -> None:
        """添加保单"""
        self.session.add(policy)

    async def list_by_user(self, user_id: int, status: str) -> list[Policy]:
        """按状态查询用户保单"""
        stmt = select(Policy).where(Policy.user_id == user_id)
        if status != "all":
            stmt = stmt.where(Policy.status == status)
        result = await self.session.scalars(stmt.order_by(Policy.effective_at.desc()))
        return result.all()

    async def find(self, user_id: int, policy_id: UUID) -> Policy | None:
        """根据id查询用户具体保单"""
        return await self.session.scalar(
            select(Policy).where(Policy.user_id == user_id, Policy.id == policy_id)
        )
