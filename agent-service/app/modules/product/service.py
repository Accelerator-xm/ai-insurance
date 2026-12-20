from decimal import Decimal

from pydantic import TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ApplicationError
from app.infra.cache import get_cache, set_cache

from .models import Product
from .repository import ProductRepository
from .schemas import ProductResponse

product_list = TypeAdapter(list[ProductResponse])
product_detail = TypeAdapter(ProductResponse)


class ProductService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = ProductRepository(session)

    async def list_product(
        self,
        category: str | None = None,
    ) -> list[ProductResponse]:
        """按险种缓存商城列表，未指定险种时查询全部在售产品。"""
        key = f"insurance:products:category:{category}" if category else "insurance:products"
        cached = await get_cache(key, product_list)
        if cached is not None:
            return cached

        products = product_list.validate_python(await self.repository.query_by_category(category))
        if products:
            await set_cache(key, product_list.dump_json(products))
        return products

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

    async def get_product(self, product_id: int) -> ProductResponse:
        """获取单个产品"""
        key = f"insurance:product:{product_id}"
        cached = await get_cache(key, product_detail)
        if cached is not None:
            return cached

        products = await self.repository.find_by_ids([product_id])
        if not products:
            raise ApplicationError(404, "PRODUCT_NOT_FOUND", "产品不存在或已下架")
        product = ProductResponse.model_validate(products[0])
        await set_cache(key, product_detail.dump_json(product))
        return product
