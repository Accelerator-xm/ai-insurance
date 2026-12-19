from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ApplicationError
from app.modules.policy.service import PolicyService
from app.modules.pricing.service import PricingService
from app.modules.product.models import Product
from app.modules.product.repository import ProductRepository

from .models import InsurancePlan, InsurancePlanItem
from .repository import InsurancePlanRepository
from .schemas import InsurancePlanCreate, InsurancePlanItemPreview, InsurancePlanPreview


def plan_status(items: list[InsurancePlanItem]) -> str:
    """
    根据已投保产品数量计算方案状态
    所有产品都投保 -> 方案insured
    部分产品投保 -> 方案applying
    所有产品都未投保 -> 方案uninsured
    """

    count = sum(item.status == "insured" for item in items)
    if count == len(items):
        return "insured"
    return "applying" if count else "uninsured"


class InsurancePlanService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = InsurancePlanRepository(session)

    async def list_plans(self, user_id: int) -> list[InsurancePlan]:
        """获取用户方案列表"""
        return await self.repository.list_by_user(user_id)

    async def get_plan(self, user_id: int, plan_id: UUID | None = None) -> InsurancePlan:
        """获取用户指定plan_id的方案"""
        plan = await self.repository.find(user_id, plan_id)
        if not plan:
            raise ApplicationError(404, "INSURANCE_PLAN_NOT_FOUND", "保险方案不存在")
        return plan

    async def validate_products(self, request: InsurancePlanCreate) -> dict[int, Product]:
        """
        校验产品有效性
        传入的请求：产品必须是数据库已有的（id和分类要一致）
        返回 {product.id: product}
        """
        ids = [item.product_id for item in request.items]
        products = await ProductRepository(self.session).find_by_ids(ids)
        by_id = {product.id: product for product in products}
        for item in request.items:
            if item.product_id not in by_id:
                raise ApplicationError(404, "PRODUCT_NOT_FOUND", "方案产品不存在或已下架")
            if by_id[item.product_id].category != item.category:
                raise ApplicationError(400, "INVALID_CATEGORY", "方案险种与产品不匹配")
        return by_id

    @staticmethod
    def check_insured(plan: InsurancePlan | None, products: dict[int, Product]) -> None:
        """
        检查是否已投保
        plan是更新前的方案，products是新方案的产品列表
        """
        if plan and any(i.status == "insured" and i.product_id not in products for i in plan.items):
            # 原方案已投保产品，但不在新方案产品列表里，报错
            raise ApplicationError(409, "ITEM_INSURED", "不能删除或替换已投保产品")

    async def preview(self, user_id: int, request: InsurancePlanCreate) -> tuple[InsurancePlanPreview, str]:
        """
        生成方案预览：
        智能体工具使用接口，生成待确认的方案和版本号，确认前不写入数据库
        """
        # 校验产品
        products = await self.validate_products(request)
        # 获取当前方案
        current = await self.repository.find(user_id)
        self.check_insured(current, products)
        # 生成草稿预览
        draft = InsurancePlanPreview(
            **request.model_dump(exclude={"items"}),
            annual_premium_budget=request.budget,
            items=[
                InsurancePlanItemPreview(**item.model_dump(), product_name=products[item.product_id].name)
                for item in request.items
            ],
        )
        # 返回待确认方案和版本号
        return draft, self.revision(current)

    @staticmethod
    def revision(plan: InsurancePlan | None) -> str:
        """获取方案版本"""
        return f"{plan.id}:{plan.version}" if plan else "new"

    async def save_current(
        self,
        user_id: int,
        request: InsurancePlanCreate,
        confirmation_id: str | None = None,
        expected_version: str | None = None,
    ) -> InsurancePlan:
        """保存当前方案"""

        async with self.session.begin():
            # 锁定用户，防止并发创建
            await self.repository.lock_user(user_id)
            # 防止重复确认，直接返回关联的已有方案
            if confirmation_id:
                saved = await self.repository.find_confirmation(confirmation_id)
                if saved:
                    return await self.get_plan(user_id, saved.plan_id)

            # 查询已有方案，加行锁
            plan = await self.repository.find(user_id, lock=True)
            # 版本不一致：预览后方案已被修改时，要求用户重新确认
            if expected_version is not None and expected_version != self.revision(plan):
                raise ApplicationError(409, "PLAN_CHANGED", "当前方案已变更，请重新确认")

            # 校验保险产品
            products = await self.validate_products(request)
            # 检查已投保产品没被删除
            self.check_insured(plan, products)

            if not plan:
                # 没有方案先创建一个
                plan = InsurancePlan(user_id=user_id, items=[])
                self.repository.add_plan(plan)
            else:
                # 更新默认方案，版本更新
                plan.version += 1

            # 更新方案项列表
            # 已有方案
            existing = {item.product_id: item for item in plan.items}
            items = []
            # 遍历新方案
            for data in request.items:
                # 从更新已有方案获取产品，没有就新建
                item = existing.get(data.product_id) or InsurancePlanItem(product=products[data.product_id])
                # 更新各个产品优先级、理由、预算信息
                item.priority = data.priority
                item.recommendation_reason = data.recommendation_reason
                item.annual_premium_budget = data.annual_premium_budget
                # 加入方案列表
                items.append(item)

            # 更新方案基本信息
            plan.items = sorted(items, key=lambda item: item.priority)
            plan.plan_name = request.plan_name
            plan.summary = request.summary
            plan.budget_note = request.budget_note
            plan.insured_profile = request.insured_profile
            plan.annual_premium_budget = request.budget
            plan.status = plan_status(items)
            await self.session.flush()

            if confirmation_id:
                # 添加确认方案项
                self.repository.add_confirmation(confirmation_id, plan.id)
            await self.session.refresh(plan, ["updated_at"])
            return plan

    async def mark_insured(
        self,
        user_id: int,
        plan_id: UUID,
        item_id: UUID,
        quote_id: UUID | None = None,
    ) -> InsurancePlan:
        """模拟投保"""

        async with self.session.begin():
            # 锁定用户，防止并发创建
            await self.repository.lock_user(user_id)
            # 获取要更新的方案
            plan = await self.repository.find(user_id, plan_id, lock=True)
            # 查找对应的产品
            item = next((i for i in plan.items if i.id == item_id), None) if plan else None

            if not item:
                raise ApplicationError(404, "PLAN_ITEM_NOT_FOUND", "方案项不存在")

            if item.status == "insured":
                # 已经投保直接返回
                return plan

            if item.product.status != "active":
                raise ApplicationError(409, "PRODUCT_INACTIVE", "产品已下架")

            # 试算记录
            quote = None
            if quote_id:
                # 获取试算记录
                quote = await PricingService(self.session).get_quote(user_id, quote_id)
                if quote.product_id != item.product_id:
                    raise ApplicationError(400, "QUOTE_MISMATCH", "报价与产品不匹配")
            # 生成保单
            # 没有试算记录就用保存的预估值
            PolicyService(self.session).issue(plan, item, quote)
            # 更新状态
            item.status = "insured"
            plan.status = plan_status(plan.items)
            plan.version += 1
            await self.session.flush()
            await self.session.refresh(plan, ["updated_at"])
            return plan
