from decimal import Decimal
from pydantic import field_validator
from app.common.schemas import BaseSchema


class ProductResponse(BaseSchema):
    """保险产品响应结果"""

    id: int
    name: str
    clause_name: str
    category: str
    insurer: str
    image_url: str | None
    description: str | None
    min_premium: Decimal | None
    max_premium: Decimal | None
    target_group: str | None
    highlights: list[str]
    status: str

    # 保险产品可能没有填写亮点信息，数据库存储null
    # 在Pydantic数据校验之前先转换成空列表
    @field_validator("highlights", mode="before")
    @classmethod
    def normalize_highlights(cls, value: list[str] | None) -> list[str]:
        return value or []