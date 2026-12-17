from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, Numeric
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.common.models import Base, CreateAtMixin, UpdateAtMixin
from app.modules.product.models import Product


class Policy(Base, CreateAtMixin, UpdateAtMixin):
    """保单及投保时的产品和保障快照"""

    __tablename__ = "policies"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    # 一条保险方案明细原则上只应该生成一份保单
    plan_item_id: Mapped[UUID | None] = mapped_column(unique=True)
    user_id: Mapped[int] = mapped_column(BigInteger)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    # 保单编号
    policy_number: Mapped[str]
    # 投保申请编号
    application_no: Mapped[str | None]
    status: Mapped[str] = mapped_column(default="active")
    # 支付 -> 公司签发 -> 生效 -> 到期
    # 生效时间
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # 到期时间
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 保单签发时间
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 支付时间
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 投保人
    holder_name: Mapped[str | None]
    # 受保人
    insured_name: Mapped[str | None]
    # 脱敏处理的身份证号码
    insured_id_no_masked: Mapped[str | None]
    insured_phone: Mapped[str | None]
    # 保额
    coverage_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    # 保费
    premium_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    # 频率
    payment_frequency: Mapped[str | None]
    # 受益人信息
    beneficiary: Mapped[dict | None] = mapped_column(JSONB)
    # 投保快照
    policy_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    # 保险保障相关的信息
    coverage_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    # 当前产品的最新信息
    current_product: Mapped[Product] = relationship(lazy="joined")

    @property
    def product(self) -> dict | Product:
        # 产品的历史快照
        # 优先使用参保时的产品信息，产品更新后不应该自动升级
        return (self.policy_snapshot or {}).get("product") or self.current_product
