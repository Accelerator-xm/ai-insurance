from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import Field

from app.common.schemas import BaseSchema


class PricingSchemaResponse(BaseSchema):
    """产品试算模板"""

    product_id: int
    scenario: str
    schema_version: str
    form_schema: dict = Field(alias="schema")


class PricingRequest(BaseSchema):
    """试算请求"""

    product_id: int | None = None
    # 试算场景，用于选择模板
    # 默认 premium_by_coverage 表示按保额试算
    scenario: str = "premium_by_coverage"
    schema_version: str | None = None
    answers: dict


class QuoteResponse(BaseSchema):
    """报价响应"""

    quote_id: UUID
    product_id: int
    plan_code: str
    pricing_mode: str
    annual_premium: Decimal
    payment_frequency: str
    # 保费明细，包含明细名称、金额和来源
    breakdown: list[dict]
    # 试算提示
    warnings: list[str]
    expires_at: datetime
