from app.core.exceptions import ApplicationError
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Product
from .repository import ProductRepository
from decimal import Decimal


class ProductService:

    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = ProductRepository(session)

    async def list_product(
        self,
        category: str | None = None,
    ) -> list[Product]:
        """获取产品列表"""
        return await self.repository.query_by_category(category)

    async def list_candidates(
        self,
        categories: list[str],
        premium_min: Decimal | None,
        limit_per_category: int,
    ) -> list[Product]:
        """按险种和保费筛选候选产品"""
        return await self.repository.find_candidates(
            categories=categories,
            premium_min=premium_min,
            limit_per_category=limit_per_category,
        )

    async def get_product(self, product_id: int) -> Product:
        """获取单个产品"""
        products = await self.repository.find_by_ids([product_id])
        if not products:
            raise ApplicationError(404, "PRODUCT_NOT_FOUND", "产品不存在或已下架")
        return products[0]
