from sqlalchemy import *
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.product.models import Product
from decimal import Decimal

class ProductRepository:

    def __init__(self, session: AsyncSession):
        self.session = session


    async def query_by_category(
        self,
        category: str | None = None,
    ) -> list[Product]:
        """
        通过分类查询产品
        
        SELECT * FROM "products"
        WHERE status = 'active' AND category = 'xxx'
        """

        # 1.动态组装查询条件
        # 1.1.产品必须是上架产品，status是active
        conditions = [Product.status == 'active']
        # 1.1.分类条件
        if category:
            conditions.append(Product.category == category)

        # 2.执行查询
        # 两种写法：
        # result = await self.session.execute(stmt)
        # products = result.scalars().all()
        #
        # result = await self.session.scalars(stmt)
        # products = result.all()
        result = await self.session.scalars(
            select(Product)
            .where(*conditions)
            .order_by(Product.id.asc())
        )

        # 3.返回结果
        return result.all()

    async def find_candidates(
        self,
        categories: list[str],
        premium_min: Decimal | None,
        limit_per_category: int,
    ) -> list[Product]:
        """获取产品列表"""
        # 每个险种查limit_per_category条，所以先定义list，收集结果
        candidate_products: list[Product] = []

        # 利用dict去重，并保留调用方传入的险种顺序，然后遍历逐个查询
        for category in dict.fromkeys(categories):
            conditions = [
                Product.status == "active",
                Product.category == category,
            ]
            if premium_min is not None:
                conditions.append(Product.min_premium < premium_min)

            # 按价格升序、id升序查询，保留limit_per_category条
            products = await self.session.scalars(
                select(Product)
                .where(*conditions)
                .order_by(
                    Product.min_premium.asc().nullslast(),
                    Product.id.asc(),
                )
                .limit(limit_per_category)
            )
            candidate_products.extend(products.all())

        return candidate_products

    async def find_by_ids(self, ids: list[int]) -> list[Product]:
        """按id列表查询"""
        result = await self.session.scalars(
            select(Product).where(Product.id.in_(ids), Product.status == "active")
        )
        return result.all()
