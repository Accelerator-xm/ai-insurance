from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.schemas import ListResponse
from app.infra.database import get_session
from app.modules.auth.router import CurrentUser

from .schemas import InsurancePlanCreate, InsurancePlanResponse
from .service import InsurancePlanService

router = APIRouter(prefix="/api/v1/insurance-plans", tags=["保险方案"])


def get_service(session: AsyncSession = Depends(get_session)) -> InsurancePlanService:
    return InsurancePlanService(session)


@router.get("", response_model=ListResponse[InsurancePlanResponse])
async def list_plans(
    user_id: CurrentUser,
    service: InsurancePlanService = Depends(get_service),
):
    """获取方案列表"""
    plans = await service.list_plans(user_id)
    return ListResponse[InsurancePlanResponse](items=plans)


@router.get("/current", response_model=InsurancePlanResponse)
async def get_current(
    user_id: CurrentUser,
    service: InsurancePlanService = Depends(get_service),
):
    """
    获取用户当前方案：
    最近更新、尚未全部投保的一份方案
    """
    return await service.get_plan(user_id)


@router.put("/current", response_model=InsurancePlanResponse)
async def save_current(
    user_id: CurrentUser,
    request: InsurancePlanCreate,
    service: InsurancePlanService = Depends(get_service),
):
    """保存当前方案"""
    return await service.save_current(user_id, request)


@router.get("/{plan_id}", response_model=InsurancePlanResponse)
async def get_plan(
    plan_id: UUID,
    user_id: CurrentUser,
    service: InsurancePlanService = Depends(get_service),
):
    """获取方案详情"""
    return await service.get_plan(user_id, plan_id)


@router.patch("/{plan_id}/items/{item_id}/insured", response_model=InsurancePlanResponse)
async def mark_insured(
    plan_id: UUID,
    item_id: UUID,
    user_id: CurrentUser,
    quote_id: UUID | None = None,
    service: InsurancePlanService = Depends(get_service),
):
    """模拟投保"""
    return await service.mark_insured(user_id, plan_id, item_id, quote_id)


# 请求方法	 含义	            典型用途
# GET	    查询资源	        获取保险方案
# POST	    创建资源或执行操作   用户注册、登录
# PUT	    整体更新资源	    保存完整保险方案
# PATCH	    部分更新资源	    修改某个产品的投保状态
# DELETE	删除资源	        删除保险方案
