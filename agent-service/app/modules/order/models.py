from decimal import Decimal
from typing import ClassVar
from uuid import UUID, uuid4

from sqlalchemy import ARRAY, BigInteger, Numeric, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class Order(Base, CreateAtMixin, UpdateAtMixin):
    """演示订单及创建时的报价快照"""

    __tablename__ = "orders"
    # 及时获取数据库生成的默认值
    __mapper_args__: ClassVar = {"eager_defaults": True}

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[int] = mapped_column(BigInteger)
    # 可能通过ai助手完成
    thread_id: Mapped[UUID | None]
    # 订单编号
    order_number: Mapped[str] = mapped_column(unique=True)
    # 防止重复确认
    confirmation_id: Mapped[str | None] = mapped_column(unique=True)
    # 幂等键：识别同一个下单请求的重复提交
    idempotency_key: Mapped[str | None] = mapped_column(unique=True)
    # 幂等请求指纹：判断重复请求内容是否一致
    idempotency_fingerprint: Mapped[str | None]
    # 订单明细
    items: Mapped[list[dict]] = mapped_column(JSONB)
    # 报价列表
    quote_ids: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid))
    # 订单总保费
    total_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    # 保险推荐方案快照
    recommendation_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(default="pending_payment")
