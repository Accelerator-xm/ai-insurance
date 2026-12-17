from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from app.modules.auth.router import CurrentUser, optional_user

from .schemas import PricingRequest, PricingSchemaResponse, QuoteResponse
from .service import PricingService

router = APIRouter(prefix="/api/v1", tags=["保费试算"])


def get_service(session: AsyncSession = Depends(get_session)) -> PricingService:
    return PricingService(session)


@router.get("/products/{product_id}/pricing-schema", response_model=PricingSchemaResponse)
async def get_schema(
    product_id: int,
    scenario: str = "premium_by_coverage",
    service: PricingService = Depends(get_service),
):
    """获取产品试算模板：用户需要填写哪些信息"""
    return await service.get_schema(product_id, scenario)


@router.post("/premium/calculate", response_model=QuoteResponse)
async def calculate(
    request: PricingRequest,
    user_id: int | None = Depends(optional_user),
    service: PricingService = Depends(get_service),
):
    """
    试算保费
    允许匿名：user_id: int | None = Depends(optional_user)
    """
    return await service.calculate(user_id, request)


@router.get("/premium/quotes/{quote_id}", response_model=QuoteResponse)
async def get_quote(
    quote_id: UUID,
    user_id: CurrentUser,
    service: PricingService = Depends(get_service),
):
    """
    获取有效报价详情
    必须登录：user_id: CurrentUser
    """
    quote = await service.get_quote(user_id, quote_id)
    return quote.result
