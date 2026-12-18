from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import AliasChoices, Field, model_validator

from app.common.schemas import BaseSchema


class OrderItem(BaseSchema):
    """订单项：产品与报价对应"""

    quote_id: UUID
    product_id: int | None = None


class OrderCreate(BaseSchema):
    """创建演示订单"""

    quote_ids: list[UUID] = Field(
        default_factory=list, validation_alias=AliasChoices("quote_ids", "quoteIds")
    )
    thread_id: UUID | None = Field(default=None, validation_alias=AliasChoices("thread_id", "threadId"))
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=160)
    confirmation_id: str | None = Field(default=None, min_length=1, max_length=60)
    items: list[OrderItem] = Field(default_factory=list)
    recommendation_snapshot: dict | None = None

    @model_validator(mode="after")
    def check_quotes(self):
        item_ids = [item.quote_id for item in self.items]
        if not self.quote_ids:
            self.quote_ids = item_ids
        if not self.quote_ids or len(self.quote_ids) != len(set(self.quote_ids)):
            raise ValueError("请选择有效且不重复的报价")
        if item_ids and item_ids != self.quote_ids:
            raise ValueError("订单项与报价列表不一致")
        return self


class OrderResponse(BaseSchema):
    """订单详情"""

    id: UUID
    user_id: int
    thread_id: UUID | None
    order_number: str
    confirmation_id: str | None
    idempotency_key: str | None
    items: list[dict]
    quote_ids: list[UUID]
    total_premium: Decimal
    recommendation_snapshot: dict | None
    status: str
    created_at: datetime
    updated_at: datetime
