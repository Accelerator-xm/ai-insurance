from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ApplicationError
from app.infra.database import AsyncSessionFactory, get_session

from .schemas import AuthResponse, LoginRequest, LogoutResponse, RegisterRequest, UserProfile
from .service import AuthService

router = APIRouter(prefix="/api/v1/auth", tags=["用户认证"])

# 从请求头获取token
# 前端请求头中携带token信息："Authorization: Bearer <token>"
# 自动解析：
#   bearer.scheme = "Bearer"
#   bearer.credentials = "abc123xyz"
# auto_error=False ：如果没有携带token不会报错，返回none
bearer = HTTPBearer(auto_error=False)


async def optional_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> int | None:
    """解析并验证用户身份"""
    # 没有token -> 未登录
    if not credentials:
        return None
    # 身份查询使用独立会话，业务 Service 可以自行开启事务
    async with AsyncSessionFactory() as session:
        return await AuthService(session).verify_access_token(credentials.credentials)


async def get_current_user(user_id: int | None = Depends(optional_user)) -> int:
    if user_id is None:
        raise ApplicationError(401, "UNAUTHORIZED", "请先登录")
    return user_id


CurrentUser = Annotated[int, Depends(get_current_user)]


def get_service(session: AsyncSession = Depends(get_session)) -> AuthService:
    return AuthService(session)


def set_cookie(response: Response, result: tuple[AuthResponse, str]) -> AuthResponse:
    """设置cookie"""
    auth, token = result
    # 设置响应头
    # refresh_token放入cookie
    response.set_cookie(
        "refresh_token",
        token,
        httponly=True,
        secure=settings.auth.cookie_secure,
        samesite="lax",
        path=router.prefix,
        max_age=settings.auth.refresh_days * 86400,
    )
    # 响应体
    return auth


@router.get("/me", response_model=UserProfile)
async def get_profile(user_id: CurrentUser, service: AuthService = Depends(get_service)):
    """获取当前登录用户的展示资料"""
    return await service.get_profile(user_id)


@router.post("/register", response_model=AuthResponse)
async def register(
    request: RegisterRequest,
    response: Response,
    service: AuthService = Depends(get_service)
) -> AuthResponse:
    """注册"""
    return set_cookie(response, await service.register(request))


@router.post("/login", response_model=AuthResponse)
async def login(
    request: LoginRequest,
    response: Response,
    service: AuthService = Depends(get_service)
) -> AuthResponse:
    """登录"""
    return set_cookie(response, await service.login(request))


@router.post("/refresh", response_model=AuthResponse)
async def refresh(
    response: Response,
    refresh_token: str = Cookie(""),
    service: AuthService = Depends(get_service)
) -> AuthResponse:
    """刷新token"""
    return set_cookie(response, await service.refresh(refresh_token))


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    response: Response,
    refresh_token: str = Cookie(""),
    service: AuthService = Depends(get_service)
) -> LogoutResponse:
    """退出登录"""
    await service.logout(refresh_token)
    # 删除cookie中的refresh_token记录
    response.delete_cookie("refresh_token", path=router.prefix)
    return LogoutResponse()
