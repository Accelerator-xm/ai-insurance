from typing import Annotated

import jwt
from fastapi import APIRouter, Cookie, Depends, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ApplicationError
from app.infra.database import AsyncSessionFactory, get_session
from .models import User
from .schemas import AuthResponse, LoginRequest, RegisterRequest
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
    try:
        claims = jwt.decode(credentials.credentials, settings.auth.jwt_secret, algorithms=["HS256"],
                            options={"require": ["user_id", "exp"]})
        user_id = int(claims["user_id"])
    except (jwt.InvalidTokenError, ValueError, TypeError) as exc:
        raise ApplicationError(401, "UNAUTHORIZED", "无效或已过期的访问令牌") from exc

    async with AsyncSessionFactory() as session:
        user = await session.get(User, user_id)
        if not user or user.status != "active":
            raise ApplicationError(401, "UNAUTHORIZED", "用户不存在或已停用")
        return user.id


async def get_current_user(user_id: int | None = Depends(optional_user)) -> int:
    if user_id is None:
        raise ApplicationError(401, "UNAUTHORIZED", "请先登录")
    return user_id


CurrentUser = Annotated[int, Depends(get_current_user)]


def get_service(session: AsyncSession = Depends(get_session)):
    return AuthService(session)


def set_cookie(response: Response, result) -> AuthResponse:
    """设置cookie"""
    auth, token = result
    # 设置响应头
    # refresh_token放入cookie
    response.set_cookie("refresh_token", token, httponly=True, secure=settings.auth.cookie_secure,
                        samesite="lax", path=router.prefix, max_age=settings.auth.refresh_days * 86400)
    # 响应体
    return auth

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


@router.post("/logout")
async def logout(
    response: Response, 
    refresh_token: str = Cookie(""), 
    service: AuthService = Depends(get_service)
):
    """退出登录"""
    await service.logout(refresh_token)
    # 删除cookie中的refresh_token记录
    response.delete_cookie("refresh_token", path=router.prefix)
    return {"ok": True}
