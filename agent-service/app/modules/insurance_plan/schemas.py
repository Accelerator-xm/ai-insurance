from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import ConfigDict, Field, field_serializer, model_validator

from app.common.schemas import BaseSchema
from app.modules.product.schemas import ProductResponse


class InsurancePlanItemCreate(BaseSchema):
    """添加产品请求"""

    product_id: int
    category: str
    priority: int = Field(default=1, ge=1)
    recommendation_reason: str | None = None
    annual_premium_budget: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)

    @field_serializer("annual_premium_budget", when_used="json-unless-none")
    def format_budget(self, value: Decimal) -> str:
        """使预览和保存时的金额格式与数据库读取结果一致"""
        return f"{value:.2f}"


class InsurancePlanCreate(BaseSchema):
    """保存保险方案的请求"""

    model_config = ConfigDict(str_strip_whitespace=True)

    plan_name: str = Field(min_length=1, max_length=120)
    summary: str | None = None
    budget_note: str | None = None
    insured_profile: dict = Field(default_factory=dict)
    items: list[InsurancePlanItemCreate] = Field(min_length=1)

    @property
    def budget(self) -> Decimal:
        # 方案各个产品预算求和
        return sum((item.annual_premium_budget or 0 for item in self.items), Decimal("0.00"))

    @model_validator(mode="after")
    def validate_items(self):
        if len({item.product_id for item in self.items}) != len(self.items):
            raise ValueError("同一方案不能重复添加产品")
        if self.budget >= 10**12:
            raise ValueError("方案总预算超出范围")
        return self


class InsurancePlanItemPreview(InsurancePlanItemCreate):
    """待确认的方案项，补充数据库中的产品名称"""

    product_name: str


class InsurancePlanItemResponse(InsurancePlanItemCreate):
    """方案项及关联产品"""

    id: UUID
    plan_id: UUID
    status: str
    product: ProductResponse


class InsurancePlanSummary(BaseSchema):
    """方案共用的基本信息"""

    plan_name: str
    summary: str | None
    budget_note: str | None
    insured_profile: dict
    annual_premium_budget: Decimal | None


class InsurancePlanPreview(InsurancePlanSummary):
    """保险方案预览"""

    items: list[InsurancePlanItemPreview]


class InsurancePlanResponse(InsurancePlanSummary):
    """保险方案详情"""

    id: UUID
    user_id: int
    version: int
    status: str
    created_at: datetime
    updated_at: datetime
    items: list[InsurancePlanItemResponse]
