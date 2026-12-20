import re
from asyncio import to_thread
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError
from pydantic import TypeAdapter
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import ApplicationError
from app.infra.cache import get_cache, set_cache

from .models import RefreshToken, User
from .repository import AuthRepository
from .schemas import AuthResponse, LoginRequest, RegisterRequest, UserProfile, UserResponse

# 密码哈希工具，默认使用 argon2
# 其他算法
# - bcrypt：简单、兼容性好，适合大多数项目
# - argon2id：目前密码哈希竞赛冠军，安全性更高
# - sha256 + 自己加盐：不推荐，容易写 bug，而且是快哈希
passwords = PasswordHash.recommended()
user_profile = TypeAdapter(UserProfile)


def token_hash(token: str) -> str:
    # encode将字符串转换成字节
    # hexdigest转换成十六进制字符串
    return sha256(token.encode()).hexdigest()


class AuthService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = AuthRepository(session)

    async def verify_access_token(self, token: str) -> int:
        """验证访问令牌并返回当前有效用户的 ID"""
        try:
            claims = jwt.decode(
                token,
                settings.auth.jwt_secret,
                algorithms=["HS256"],
                options={"require": ["user_id", "exp"]},
            )
            user_id = int(claims["user_id"])
        except (jwt.InvalidTokenError, ValueError, TypeError) as exc:
            raise ApplicationError(401, "UNAUTHORIZED", "无效或已过期的访问令牌") from exc

        if not await self.repository.is_active(user_id):
            raise ApplicationError(401, "UNAUTHORIZED", "用户不存在或已停用")
        return user_id

    async def get_profile(self, user_id: int) -> UserProfile:
        """只缓存展示资料，账号状态仍由鉴权实时检查。"""
        key = f"insurance:user:{user_id}:profile"
        cached = await get_cache(key, user_profile)
        if cached is not None:
            return cached

        user = await self.repository.find_by_id(user_id)
        if not user:
            raise ApplicationError(404, "USER_NOT_FOUND", "用户不存在")
        profile = UserProfile.model_validate(user)
        await set_cache(key, user_profile.dump_json(profile))
        return profile

    async def register(self, request: RegisterRequest) -> tuple[AuthResponse, str]:
        """注册"""
        username = request.username.strip()
        email = request.email.strip().lower()

        # 用户名、邮箱、密码格式检查
        if (
            not username
            or len(username) > 80
            or len(request.password) < 6
            or len(email) > 160
            or not re.fullmatch(r"[^@\s]+@[^@\s]+", email)
        ):
            raise ApplicationError(400, "INVALID_REGISTER_REQUEST", "请检查用户名、邮箱和密码长度")

        # 检查用户名和邮箱是否存在
        if await self.repository.find_user(username, email):
            raise ApplicationError(409, "USER_EXISTS", "用户名或邮箱已存在")

        # 添加用户
        # to_thread()：将一个同步函数放到单独的线程中执行，避免阻塞当前的异步事件循环
        # 密码哈希是一个计算密集型操作，需要进行一定量的 CPU 和内存计算
        # 如果直接在异步函数中调用：执行期间，它会占用当前线程，阻塞事件循环
        # to_thread()会将同步哈希任务交给线程池中的工作线程执行
        # passwords.hash(password) 密码加密
        user = User(
            username=username,
            email=email,
            display_name=username,
            password_hash=await to_thread(passwords.hash, request.password),
        )
        self.repository.add_user(user)
        try:
            await self.session.flush()  # 发送到数据库但不commit
        except IntegrityError as exc:
            raise ApplicationError(409, "USER_EXISTS", "用户名或邮箱已存在") from exc
        # 注册完直接登录
        return await self.issue(user)

    async def login(self, request: LoginRequest) -> tuple[AuthResponse, str]:
        """登录"""
        username = request.username.strip()
        # 同一个输入框支持用户名和邮箱，邮箱统一按小写查询
        user = await self.repository.find_user(username, username.lower())

        try:
            # passwords.verify(password, password_hash) 密码验证
            valid = user and await to_thread(passwords.verify, request.password, user.password_hash)
        except UnknownHashError:
            valid = False

        if not valid:
            raise ApplicationError(400, "INVALID_CREDENTIALS", "用户名/邮箱或密码错误")
        # 生成登录token
        return await self.issue(user)

    async def issue(self, user: User) -> tuple[AuthResponse, str]:
        """签发 Token"""

        if user.status != "active":
            raise ApplicationError(400, "INACTIVE_USER", "用户已被停用")

        now = datetime.now(UTC)
        # 生成 Access Token
        # JWT 是一种用于在客户端和服务器之间传递身份信息的令牌格式
        # 三个部分组成：
        #   Header：声明令牌类型和签名算法
        #   Payload：存放用户 ID、用户名、过期时间等信息
        #   Signature：使用密钥生成签名，防止内容被篡改
        # jti：JWT 唯一标识符，可用于单个 Token 撤销；Token 黑名单；登录会话追踪；防止某个 Token 被重复使用
        # token_urlsafe() 是 Python 的随机令牌生成函数，会生成适合 URL 安全传输的随机字符串
        # HS256：使用 HMAC-SHA256 算法进行签名，对称签名算法，签发和验证使用同一个密钥
        access = jwt.encode(
            {
                "user_id": user.id,
                "username": user.username,
                "jti": token_urlsafe(16),
                "exp": now + timedelta(minutes=settings.auth.access_minutes),
            },
            settings.auth.jwt_secret,
            algorithm="HS256",
        )
        # 生成 Refresh Token
        refresh = token_urlsafe(32)
        # 将 Refresh Token 的哈希值保存到数据库
        refresh_token = RefreshToken(
            token_hash=token_hash(refresh),
            user_id=user.id,
            expires_at=now + timedelta(days=settings.auth.refresh_days),
        )
        self.repository.add_refresh_token(refresh_token)
        await self.session.commit()
        return AuthResponse(access_token=access, user=UserResponse.model_validate(user)), refresh

    async def refresh(self, token: str) -> tuple[AuthResponse, str]:
        """刷新token"""
        # 删除旧refresh token记录
        user_id = await self.repository.revoke(token_hash(token))
        if not user_id:
            raise ApplicationError(401, "INVALID_REFRESH_TOKEN", "登录已过期，请重新登录")
        # 获取对应user
        user = await self.repository.find_by_id(user_id)
        if not user:
            raise ApplicationError(404, "USER_NOT_FOUND", "用户不存在")
        # 重新生成token
        return await self.issue(user)

    async def logout(self, token: str):
        """登出"""
        # 删除数据库refresh token记录
        await self.repository.revoke(token_hash(token))
        await self.session.commit()
