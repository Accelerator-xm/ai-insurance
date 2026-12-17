from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, ForeignKey, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.common.models import Base, UpdateAtMixin
from app.modules.policy.models import Policy


class Claim(Base, UpdateAtMixin):
    """理赔记录"""

    __tablename__ = "claims"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger)
    policy_id: Mapped[UUID | None] = mapped_column(ForeignKey("policies.id"))
    # 理赔案件编号
    claim_number: Mapped[str | None]
    # 理赔类型
    claim_type: Mapped[str]
    # 理赔金额
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    description: Mapped[str | None]
    # 状态
    status: Mapped[str]
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    policy: Mapped[Policy | None] = relationship(
        lazy="joined", primaryjoin="and_(Claim.policy_id == Policy.id, Claim.user_id == Policy.user_id)"
    )
