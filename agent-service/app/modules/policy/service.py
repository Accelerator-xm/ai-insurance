from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ApplicationError
from app.modules.insurance_plan.models import InsurancePlan, InsurancePlanItem
from app.modules.pricing.models import PremiumQuote
from app.modules.product.schemas import ProductResponse

from .models import Policy
from .repository import PolicyRepository
from .schemas import PolicyResponse


class PolicyService:
    def __init__(self, session: AsyncSession):
        self.repository = PolicyRepository(session)

    async def list_policies(self, user_id: int, status: str = "active") -> list[PolicyResponse]:
        """按状态查询用户保单"""
        if status == "cancelled":
            status = "terminated"
        policies = await self.repository.list_by_user(user_id, status)
        return [PolicyResponse.model_validate(policy) for policy in policies]

    async def get_policy(self, user_id: int, policy_id: UUID) -> PolicyResponse:
        """获取保单详情"""
        policy = await self.repository.find(user_id, policy_id)
        if not policy:
            raise ApplicationError(404, "POLICY_NOT_FOUND", "保单不存在")
        return PolicyResponse.model_validate(policy)

    def issue(self, plan: InsurancePlan, item: InsurancePlanItem, quote: PremiumQuote | None) -> None:
        """生成保单"""

        now = datetime.now(UTC)
        number = uuid4().hex.upper()
        answers = quote.answers if quote else {}
        product = ProductResponse.model_validate(item.product)
        policy = Policy(
            plan_item_id=item.id,
            user_id=plan.user_id,
            product_id=item.product_id,
            policy_number=f"POL-DEMO-{number}",
            application_no=f"APP-DEMO-{number}",
            effective_at=now,
            issued_at=now,
            paid_at=now,
            # 过期时间
            expires_at=None
            if answers.get("coverage.coverage_period") == "lifetime"    # 终身
            else now + timedelta(days=365), # 一年

            insured_name=plan.insured_profile.get("name"),
            holder_name=plan.insured_profile.get("holder_name"),
            payment_frequency="annual",
            # 没有试算记录就用预算值：item.annual_premium_budget
            premium_amount=quote.total_premium if quote else item.annual_premium_budget,
            coverage_amount=answers.get("coverage.coverage_amount"),
            policy_snapshot={
                "plan_id": str(plan.id),
                "plan_name": plan.plan_name,
                "product": product.model_dump(mode="json"),
                "insured_profile": plan.insured_profile,
                "recommendation_reason": item.recommendation_reason,
                "quote_id": str(quote.id) if quote else None,
                "premium_source": "mock_adapter" if quote else "plan_budget",
            },
            coverage_snapshot={
                "category": product.category,
                "highlights": product.highlights,
                "coverage_amount": answers.get("coverage.coverage_amount"),
                "deductible": answers.get("coverage.deductible"),
                "answers": answers,
            },
        )
        self.repository.add_policy(policy)
