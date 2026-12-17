from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, Numeric
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class ProductPricingSchema(Base, CreateAtMixin):
    """
    产品保费试算模板：
    不同的保险产品进行保费试算时，需要用户填写哪些信息
    """

    __tablename__ = "product_pricing_schemas"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    # 试算场景，用于选择模板
    # 默认 premium_by_coverage 表示按保额试算
    scenario: Mapped[str]
    schema_version: Mapped[str]
    # 表单字段、类型、必填要求、范围和可选项等配置
    schema_json: Mapped[dict] = mapped_column(JSONB)
    # draft 草稿、active 启用、inactive 停用
    status: Mapped[str]
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InsurerApiAdapter(Base):
    """
    保险公司试算接口适配器：
    应该使用哪一种试算服务来计算保费
    """

    __tablename__ = "insurer_api_adapters"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    # 保险公司试算适配器的编码
    # 例如："mock_zhongan"，众安模拟试算适配器
    insurer_code: Mapped[str]
    # 试算服务类型：mock 使用本地模拟计算，http 表示通过 HTTP 接口调用
    adapter_type: Mapped[str]
    status: Mapped[str]


class ProductPricingBinding(Base, UpdateAtMixin):
    """产品、试算模板与适配器的绑定关系"""

    __tablename__ = "product_pricing_bindings"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    pricing_schema_id: Mapped[UUID] = mapped_column(ForeignKey("product_pricing_schemas.id"))
    adapter_id: Mapped[UUID] = mapped_column(ForeignKey("insurer_api_adapters.id"))
    # 具体的计价规则：基础保费、各种系数
    mock_config: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str]


class PremiumQuote(Base, CreateAtMixin):
    """保费试算记录"""

    __tablename__ = "premium_quotes"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[int | None] = mapped_column(BigInteger)
    product_id: Mapped[int] = mapped_column(BigInteger)
    # 本次采用的试算模板 ID
    pricing_schema_id: Mapped[UUID]
    schema_version: Mapped[str]
    # 本次采用的适配器 ID
    adapter_id: Mapped[UUID]
    # 请求参数
    request_params: Mapped[dict] = mapped_column(JSONB)
    # 按模板校验、整理后的试算参数
    answers: Mapped[dict] = mapped_column(JSONB)
    # 完整报价响应的 JSON 快照，包含保费、明细、提示和有效期等
    result: Mapped[dict] = mapped_column(JSONB)
    # 本次报价总保费
    total_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    # 计价方式
    pricing_mode: Mapped[str]
    # 报价到期时间，当前设为生成后 30 分钟，到期后使用报价会被拒绝
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
