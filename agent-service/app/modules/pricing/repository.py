from uuid import UUID

from sqlalchemy import Row, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.product.models import Product

from .models import (
    InsurerApiAdapter,
    PremiumQuote,
    ProductPricingBinding,
    ProductPricingSchema,
)


class PricingRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def find_schema(self, product_id: int, scenario: str) -> Row | None:
        """查询上架产品在指定场景下最新启用的试算模板及计价配置"""
        result = await self.session.execute(
            select(
                ProductPricingSchema.id,
                ProductPricingSchema.schema_version,
                ProductPricingSchema.schema_json,
                ProductPricingBinding.mock_config,
                InsurerApiAdapter.id.label("adapter_id"),
                InsurerApiAdapter.insurer_code,
            )
            .select_from(ProductPricingSchema)
            # 内连接
            .join(Product)
            # 外连接
            # 未绑定可用的试算服务时，仍可查询模板，只有在实际计算保费时才提示没有绑定试算服务
            .outerjoin(
                ProductPricingBinding,
                and_(
                    ProductPricingBinding.pricing_schema_id == ProductPricingSchema.id,
                    ProductPricingBinding.product_id == ProductPricingSchema.product_id,
                    ProductPricingBinding.status == "active",
                ),
            )
            .outerjoin(
                InsurerApiAdapter,
                and_(
                    InsurerApiAdapter.id == ProductPricingBinding.adapter_id,
                    InsurerApiAdapter.status == "active",
                    InsurerApiAdapter.adapter_type == "mock",
                ),
            )
            .where(
                Product.status == "active",
                ProductPricingSchema.product_id == product_id,
                ProductPricingSchema.scenario == scenario,
                ProductPricingSchema.status == "active",
            )
            .order_by(
                ProductPricingSchema.activated_at.desc().nullslast(),
                ProductPricingSchema.created_at.desc(),
                ProductPricingBinding.updated_at.desc(),
            )
            .limit(1)
        )
        return result.first()

    def add_quote(self, quote: PremiumQuote) -> None:
        """添加试算记录"""
        self.session.add(quote)

    async def find_quotes(self, user_id: int, ids: list[UUID]) -> dict[UUID, PremiumQuote]:
        """查询指定用户指定id的试算记录"""
        quotes = await self.session.scalars(
            select(PremiumQuote).where(PremiumQuote.user_id == user_id, PremiumQuote.id.in_(ids))
        )
        return {quote.id: quote for quote in quotes}
