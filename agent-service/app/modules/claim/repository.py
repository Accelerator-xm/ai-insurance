from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Claim


class ClaimRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_by_user(self, user_id: int, policy_id: UUID | None, status: str | None) -> list[Claim]:
        """按保单和理赔状态查询用户的理赔记录列表"""
        stmt = select(Claim).where(Claim.user_id == user_id)
        if policy_id:
            # 保单筛选
            stmt = stmt.where(Claim.policy_id == policy_id)
        if status and status != "all":
            # 状态筛选
            stmt = stmt.where(Claim.status == status)
        result = await self.session.scalars(stmt.order_by(Claim.updated_at.desc()))
        return result.all()

    async def find(self, user_id: int, claim_id: UUID) -> Claim | None:
        """查询用户指定id的记录"""
        return await self.session.scalar(select(Claim).where(Claim.id == claim_id, Claim.user_id == user_id))
