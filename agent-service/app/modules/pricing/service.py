from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ApplicationError

from .adapter import MockPricingAdapter, validate_answers
from .models import PremiumQuote
from .repository import PricingRepository
from .schemas import PricingRequest, PricingSchemaResponse, QuoteResponse


class PricingService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = PricingRepository(session)

    async def get_schema(self, product_id: int, scenario: str) -> PricingSchemaResponse:
        """获取产品在指定场景下的试算模板"""
        row = await self.repository.find_schema(product_id, scenario)
        if not row:
            raise ApplicationError(404, "PRICING_SCHEMA_NOT_FOUND", "该产品暂未配置试算模板")
        return PricingSchemaResponse(
            product_id=product_id,
            scenario=scenario,
            schema_version=row.schema_version,
            schema=row.schema_json,
        )

    async def calculate(self, user_id: int | None, request: PricingRequest) -> QuoteResponse:
        """按模板校验参数，试算保费并保存报价"""
        
        if request.product_id is None:
            raise ApplicationError(400, "INVALID_PRICING_PARAMS", "请指定产品")
        # 获取试算模板和适配器
        row = await self.repository.find_schema(request.product_id, request.scenario)
        if not row or not row.adapter_id:
            raise ApplicationError(404, "PRICING_BINDING_NOT_FOUND", "该产品暂未绑定试算服务")
        if request.schema_version and request.schema_version != row.schema_version:
            raise ApplicationError(409, "PRICING_SCHEMA_CHANGED", "试算模板已更新，请刷新后重新试算")

        # 动态表单校验
        values = validate_answers(row.schema_json, request.answers)
        # 计算保费
        premium = MockPricingAdapter().calculate(row.mock_config, values)
        # 响应格式
        result = QuoteResponse(
            quote_id=uuid4(),
            product_id=request.product_id,
            plan_code=values["plan_code"],
            pricing_mode="mock_adapter",
            annual_premium=premium,
            payment_frequency="annual",
            breakdown=[
                {
                    "item": "main",
                    "name": values["plan_code"],
                    "premium": str(premium),
                    "source": {"adapter": row.insurer_code, "mode": "mock"},
                }
            ],
            warnings=["仅供教学演示，实际保费以承保公司试算和核保结果为准。"],
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )
        # 保存本次计算记录
        quote = PremiumQuote(
            id=result.quote_id,
            user_id=user_id,
            product_id=request.product_id,
            pricing_schema_id=row.id,
            schema_version=row.schema_version,
            adapter_id=row.adapter_id,
            request_params=request.model_dump(),
            answers=values,
            result=result.model_dump(mode="json"),
            total_premium=premium,
            pricing_mode=result.pricing_mode,
            expires_at=result.expires_at,
        )
        self.repository.add_quote(quote)
        await self.session.commit()
        return result

    async def get_quote(self, user_id: int, quote_id: UUID) -> PremiumQuote:
        """获取当前用户的一份有效报价"""
        # 从只有一个元素的列表或元组中解包出 quote
        (quote,) = await self.get_quotes(user_id, [quote_id])
        return quote

    async def get_quotes(self, user_id: int, ids: list[UUID]) -> list[PremiumQuote]:
        """校验报价归属及有效期，按请求顺序返回报价"""
        quotes = await self.repository.find_quotes(user_id, ids)
        if len(quotes) != len(ids):
            # 存在报价不存在
            raise ApplicationError(404, "QUOTE_NOT_FOUND", "报价不存在，请登录后重新试算")
        if any(q.expires_at <= datetime.now(UTC) for q in quotes.values()):
            # 存在报价过期
            raise ApplicationError(409, "QUOTE_EXPIRED", "报价已过期，请重新试算")
        # 按照原ids列表顺序返回
        return [quotes[quote_id] for quote_id in ids]
