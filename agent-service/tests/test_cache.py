import json
import unittest
from decimal import Decimal
from unittest.mock import AsyncMock, patch

from redis.exceptions import ConnectionError

from app.core.exceptions import ApplicationError
from app.modules.auth.models import User
from app.modules.product.models import Product

# 离线测试无需配置真实模型凭据
with patch.dict(
    "os.environ",
    APP_NAME="test",
    DASHSCOPE_NAME="",
    DASHSCOPE_API_KEY="",
    DASHSCOPE_BASE_URL="",
    MINERU_TOKEN="",
):
    from app.modules.auth.service import AuthService
    from app.modules.product.service import ProductService


class CacheTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.redis = self.enterContext(patch("app.infra.cache.redis_client", new_callable=AsyncMock))
        self.redis.get.return_value = None
        self.service = ProductService(AsyncMock())
        self.service.repository = AsyncMock()
        self.product = Product(
            id=6,
            name="医疗险",
            category="medical",
            insurer="测试保险",
            clause_name="医疗险.pdf",
            min_premium=Decimal("255.00"),
            status="active",
        )

    async def test_product_list(self):
        query = self.service.repository.query_by_category
        query.return_value = [self.product]
        await self.service.list_product()
        self.assertEqual(self.redis.set.await_args.args[0], "insurance:products")

        result = await self.service.list_product("medical")
        key, data = self.redis.set.await_args.args
        self.assertEqual(key, "insurance:products:category:medical")
        self.assertEqual(self.redis.set.await_args.kwargs["ex"], 300)
        self.redis.get.return_value = data
        self.assertEqual(await self.service.list_product("medical"), result)
        self.redis.get.assert_awaited_with(key)
        self.assertEqual(query.await_count, 2)

    async def test_product_detail(self):
        query = self.service.repository.find_by_ids
        query.return_value = [self.product]
        result = await self.service.get_product(6)
        key, data = self.redis.set.await_args.args
        self.assertEqual(key, "insurance:product:6")
        self.redis.get.return_value = data
        self.assertEqual(await self.service.get_product(6), result)
        self.assertEqual(result.min_premium, Decimal("255.00"))
        self.assertEqual(result.highlights, [])
        query.assert_awaited_once_with([6])

    async def test_missing_product(self):
        self.service.repository.query_by_category.return_value = []
        self.assertEqual(await self.service.list_product("unknown"), [])
        self.service.repository.find_by_ids.return_value = []
        with self.assertRaises(ApplicationError) as error:
            await self.service.get_product(999)
        self.assertEqual(error.exception.status_code, 404)
        self.redis.set.assert_not_awaited()

    async def test_redis_unavailable(self):
        self.redis.get.side_effect = ConnectionError()
        self.redis.set.side_effect = ConnectionError()
        self.service.repository.find_by_ids.return_value = [self.product]
        self.assertEqual((await self.service.get_product(6)).id, 6)

    async def test_invalid_cache(self):
        self.redis.get.return_value = b"{bad"
        self.service.repository.find_by_ids.return_value = [self.product]
        product = await self.service.get_product(6)
        key, data = self.redis.set.await_args.args
        self.assertEqual(key, "insurance:product:6")
        self.assertEqual(json.loads(data), product.model_dump(mode="json"))

    async def test_disabled_user(self):
        service = AuthService(AsyncMock())
        service.repository.is_active = AsyncMock(return_value=False)
        with (
            patch("app.modules.auth.service.jwt.decode", return_value={"user_id": 1}),
            self.assertRaises(ApplicationError) as error,
        ):
            await service.verify_access_token("token")
        self.assertEqual(error.exception.status_code, 401)
        service.repository.is_active.assert_awaited_once_with(1)
        self.redis.get.assert_not_awaited()

    async def test_profile(self):
        service = AuthService(AsyncMock())
        service.repository.find_by_id = AsyncMock(
            return_value=User(
                id=1,
                username="demo",
                display_name="演示用户",
                email="demo@example.org",
                password_hash="secret",
            )
        )
        profile = await service.get_profile(1)
        key, data = self.redis.set.await_args.args
        self.assertEqual(key, "insurance:user:1:profile")
        self.assertEqual(json.loads(data), {"id": 1, "username": "demo", "display_name": "演示用户"})
        self.redis.get.return_value = data
        self.assertEqual(await service.get_profile(1), profile)
        service.repository.find_by_id.assert_awaited_once_with(1)
