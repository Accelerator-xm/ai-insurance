"""为预置的 demo 用户首次设置密码，便于体验已有保单和理赔记录。"""

import asyncio
from getpass import getpass

from sqlalchemy import update

from app.infra.database import AsyncSessionFactory, close_database
from app.modules.auth.models import User
from app.modules.auth.service import passwords


async def main() -> None:
    password = getpass("请设置 demo 用户密码（至少 6 位）：")
    if len(password) < 6:
        raise SystemExit("密码长度不足")
    async with AsyncSessionFactory.begin() as session:
        result = await session.execute(
            update(User)
            .where(User.username == "demo", User.password_hash == "$2a$12$demo.password.hash.placeholder")
            .values(password_hash=passwords.hash(password))
        )
    await close_database()
    print("设置成功" if result.rowcount else "未找到使用占位密码的 demo 用户")


if __name__ == "__main__":
    asyncio.run(main())
