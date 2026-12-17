from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.schemas import ListResponse
from app.infra.database import get_session
from app.modules.auth.router import CurrentUser

from .schemas import PolicyResponse
from .service import PolicyService

router = APIRouter(prefix="/api/v1/policies", tags=["保单管理"])


def get_service(session: AsyncSession = Depends(get_session)) -> PolicyService:
    return PolicyService(session)


@router.get("", response_model=ListResponse[PolicyResponse])
async def list_policies(
    user_id: CurrentUser,
    status: str = "active",
    service: PolicyService = Depends(get_service),
):
    """获取保单列表"""
    policies = await service.list_policies(user_id, status)
    return ListResponse[PolicyResponse](items=policies)


@router.get("/{policy_id}", response_model=PolicyResponse)
async def get_policy(
    policy_id: UUID,
    user_id: CurrentUser,
    service: PolicyService = Depends(get_service),
):
    """获取保单详情"""
    return await service.get_policy(user_id, policy_id)
