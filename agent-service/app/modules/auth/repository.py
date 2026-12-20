from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import RefreshToken, User


class AuthRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    def add_user(self, user: User):
        self.session.add(user)

    def add_refresh_token(self, token: RefreshToken):
        self.session.add(token)

    async def is_active(self, user_id: int) -> bool:
        """鉴权只查询有效账号 ID。"""
        stmt = select(User.id).where(User.id == user_id, User.status == "active")
        return await self.session.scalar(stmt) is not None

    async def find_by_id(self, user_id: int) -> User | None:
        return await self.session.get(User, user_id)

    async def find_user(self, username: str, email: str) -> User | None:
        """通过用户名或邮箱查找用户"""
        return await self.session.scalar(
            select(User).where(or_(User.username == username, User.email == email))
        )

    async def revoke(self, token_hash: str) -> int | None:
        """删除一个尚未过期的 Refresh Token"""
        return await self.session.scalar(
            delete(RefreshToken)
            .where(RefreshToken.token_hash == token_hash, RefreshToken.expires_at > func.now())
            .returning(RefreshToken.user_id) # 返回用户id
        )
