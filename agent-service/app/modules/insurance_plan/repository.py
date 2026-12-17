from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import User

from .models import InsurancePlan, PlanConfirmation


class InsurancePlanRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    def add_plan(self, plan: InsurancePlan) -> None:
        self.session.add(plan)

    def add_confirmation(self, confirmation_id: str, plan_id: UUID) -> None:
        self.session.add(PlanConfirmation(id=confirmation_id, plan_id=plan_id))

    async def find_confirmation(self, confirmation_id: str) -> PlanConfirmation | None:
        return await self.session.get(PlanConfirmation, confirmation_id)

    async def lock_user(self, user_id: int) -> None:
        # 对用户行加行锁
        await self.session.execute(select(User.id).where(User.id == user_id).with_for_update())

    def by_user(self, user_id: int) -> Select[tuple[InsurancePlan]]:
        """查询语句：根据用户id查询方案列表"""
        # 按更新时间排序
        return (
            select(InsurancePlan)
            .where(InsurancePlan.user_id == user_id)
            .order_by(InsurancePlan.updated_at.desc(), InsurancePlan.created_at.desc())
        )

    async def list_by_user(self, user_id: int) -> list[InsurancePlan]:
        """获取指定用户的方案列表"""
        result = await self.session.scalars(self.by_user(user_id))
        return result.all()

    async def find(
        self, user_id: int, plan_id: UUID | None = None, lock: bool = False
    ) -> InsurancePlan | None:
        """查找指定方案"""
        # 根据用户查找
        stmt = self.by_user(user_id)
        if plan_id:
            # 添加方案id查询条件
            stmt = stmt.where(InsurancePlan.id == plan_id)
        else:
            # 未给方案id，默认最近更新（根据用户查找已有）、尚未全部投保的一份方案（!= "insured"）
            stmt = stmt.where(InsurancePlan.status != "insured")
        if lock:
            # 控制是否对查询结果加数据库行锁，防止其他事务同时修改该行数据
            stmt = stmt.with_for_update()
        return await self.session.scalar(stmt.limit(1))
