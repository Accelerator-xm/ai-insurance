from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import field_validator

from app.common.schemas import BaseSchema
from app.modules.product.schemas import ProductResponse


class PolicyResponse(BaseSchema):
    """保单详情"""

    id: UUID
    plan_item_id: UUID | None
    user_id: int
    product_id: int
    # 保单编号
    policy_number: str
    # 投保申请编号
    application_no: str | None
    status: str
    effective_at: datetime
    expires_at: datetime | None
    holder_name: str | None
    insured_name: str | None
    insured_id_no_masked: str | None
    insured_phone: str | None
    coverage_amount: Decimal | None
    premium_amount: Decimal | None
    payment_frequency: str | None
    beneficiary: dict | None
    policy_snapshot: dict | None
    coverage_snapshot: dict | None
    product: ProductResponse

    @field_validator("status")
    @classmethod
    def normalize_status(cls, value: str) -> str:
        return "cancelled" if value == "terminated" else value
