from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ApplicationError

from .exceptions import ChatThreadNotFound
from .models import ChatThread


class ChatThreadRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    def add_chat_thread(self, chat_thread: ChatThread):
        """添加会话"""
        self.session.add(chat_thread)

    async def list_by_user(self, user_id: int) -> list[ChatThread]:
        """查询用户会话列表"""
        # 1.根据user_id查询会话
        threads = await self.session.scalars(
            # SELECT * FROM chat_threads WHERE user_id = 1 ORDER BY update_at DESC
            select(ChatThread)
            .where(ChatThread.user_id == user_id)
            .order_by(ChatThread.updated_at.desc(), ChatThread.created_at.desc())
        )
        # 2.返回列表
        return threads.all()

    async def delete(self, chat_thread: ChatThread) -> None:
        # 删除会话
        await self.session.delete(chat_thread)

    async def required_owner(self, user_id: int, thread_id: UUID, lock: bool = False) -> ChatThread:
        """校验指定会话是否属于指定用户"""
        stmt = select(ChatThread).where(ChatThread.id == thread_id, ChatThread.user_id == user_id)
        if lock:
            # 加行锁
            # 避免多个 Agent 请求同时操作同一个会话状态。
            stmt = stmt.with_for_update(nowait=True)
        try:
            thread = await self.session.scalar(stmt)
        except DBAPIError as exc:
            if getattr(exc.orig, "sqlstate", None) == "55P03":
                raise ApplicationError(409, "THREAD_BUSY", "会话正在处理中，请稍后再试") from exc
            raise
        if not thread:
            raise ChatThreadNotFound()
        return thread
