from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, ForeignKey, Numeric
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.common.models import Base, CreateAtMixin, UpdateAtMixin
from app.modules.product.models import Product


class InsurancePlan(Base, CreateAtMixin, UpdateAtMixin):
    """用户的保险方案"""

    __tablename__ = "insurance_plans"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[int] = mapped_column(BigInteger)
    plan_name: Mapped[str]
    summary: Mapped[str | None]
    budget_note: Mapped[str | None]
    # 被保险人信息
    insured_profile: Mapped[dict] = mapped_column(JSONB)
    annual_premium_budget: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(default="uninsured")
    version: Mapped[int] = mapped_column(default=1)
    # relationship() 是 SQLAlchemy 在 ORM 层面建立表与表之间的对象关联
    # cascade="all, delete-orphan" 表示级联删除
    # 可以直接使用 .items获得详情列表
    items: Mapped[list[InsurancePlanItem]] = relationship(
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="InsurancePlanItem.priority, InsurancePlanItem.product_id",
    )
    # lazy加载策略
    # select：访问属性时再查询
    # joined：JOIN 联表查询
    # selectin：SELECT + IN 批量查询
    # subquery：子查询加载，通过子查询获取关联数据


class InsurancePlanItem(Base, CreateAtMixin, UpdateAtMixin):
    """方案中的产品、预算和投保状态"""

    __tablename__ = "insurance_plan_items"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("insurance_plans.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    priority: Mapped[int]
    recommendation_reason: Mapped[str | None]
    annual_premium_budget: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(default="uninsured")
    # 这里使用联表查询，可以通过 .product 获得产品信息
    product: Mapped[Product] = relationship(lazy="joined")

    # 属性装饰器
    @property
    def category(self) -> str:
        # .category = .product.category
        return self.product.category


class PlanConfirmation(Base):
    """用户确认记录，同一次确认只保存一次方案"""

    __tablename__ = "plan_confirmations"

    id: Mapped[str] = mapped_column(primary_key=True)
    plan_id: Mapped[UUID] = mapped_column(ForeignKey("insurance_plans.id"))
