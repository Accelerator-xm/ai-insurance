from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.schemas import ListResponse
from app.core.config import APP_ROOT
from app.core.exceptions import ApplicationError
from app.infra.database import get_session
from app.modules.auth.router import CurrentUser

from .schemas import ClaimGuideResponse, ClaimResponse
from .service import ClaimService

router = APIRouter(prefix="/api/v1", tags=["理赔记录与指引"])


def get_service(session: AsyncSession = Depends(get_session)) -> ClaimService:
    return ClaimService(session)


@router.get("/claims", response_model=ListResponse[ClaimResponse])
async def list_claims(
    user_id: CurrentUser,
    policy_id: UUID | None = None,
    status: str | None = None,
    service: ClaimService = Depends(get_service),
):
    """
    获取理赔记录列表
    - 无路径参数：查询当前用户全部理赔记录
    - ?status=reviewing：正在审核的记录
    - ?policy_id=指定UUID：指定保单的记录
    - 都指定的记录
    """
    claims = await service.list_claims(user_id, policy_id, status)
    return ListResponse[ClaimResponse](items=claims)


@router.get("/claims/{claim_id}", response_model=ClaimResponse)
async def get_claim(
    claim_id: UUID,
    user_id: CurrentUser,
    service: ClaimService = Depends(get_service),
):
    """获取理赔记录详情"""
    return await service.get_claim(user_id, claim_id)


@router.get("/claim-guides/application-form", response_class=FileResponse)
async def download_application_form() -> FileResponse:
    """下载教学版理赔申请表"""
    # 路径
    path = APP_ROOT / "data" / "claim-application.pdf"
    if not path.is_file():
        raise ApplicationError(404, "APPLICATION_FORM_NOT_FOUND", "理赔申请表不存在")
    # 返回文件
    return FileResponse(path, media_type="application/pdf", filename="理赔申请表（教学版）.pdf")


@router.get("/claim-guides/{policy_id}", response_model=ClaimGuideResponse)
async def get_guide(
    policy_id: UUID,
    user_id: CurrentUser,
    service: ClaimService = Depends(get_service),
):
    """获取保单的理赔办理指引"""
    return await service.get_guide(user_id, policy_id)
