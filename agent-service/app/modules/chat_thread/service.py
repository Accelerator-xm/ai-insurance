from uuid import UUID

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.events import checked_text, pending_interrupt

from .models import ChatThread
from .repository import ChatThreadRepository
from .schemas import ChatHistoryResponse, ChatMessageResponse


class ChatThreadService:
    def __init__(self, session: AsyncSession, agent: CompiledStateGraph):
        self.session = session
        self.repository = ChatThreadRepository(session)
        self.agent = agent

    async def add(self, user_id: int, title: str) -> ChatThread:
        """添加会话"""
        # 用上下文管理，开启事务，运行完成，自动commit，出现异常，自动rollback
        async with self.session.begin():
            # 创建对象，对象 映射 到数据库 一条数据
            chat_thread = ChatThread(user_id=user_id, title=title)
            # 新增对象，就是插入一条数据
            self.repository.add_chat_thread(chat_thread)

            return chat_thread

    async def list_by_user(self, user_id: int) -> list[ChatThread]:
        return await self.repository.list_by_user(user_id)

    async def remove(self, user_id: int, thread_id: UUID) -> None:
        async with self.session.begin():
            # 1.查询会话，校验会话是否属于当前用户
            chat_thread = await self.repository.required_owner(user_id, thread_id, lock=True)
            # 2.删除会话的历史消息（State的所有的快照）
            await self.agent.checkpointer.adelete_thread(str(thread_id))
            # 3.删除会话
            await self.repository.delete(chat_thread)

    async def rename(self, user_id: int, thread_id: UUID, title: str) -> ChatThread:
        async with self.session.begin():
            # 1.查询会话，校验会话是否属于当前用户
            chat_thread = await self.repository.required_owner(user_id, thread_id, lock=True)
            # 2.修改标题
            chat_thread.title = title
            # 3.刷新数据
            await self.session.flush()
            await self.session.refresh(chat_thread)
            # 4.返回
            return chat_thread

    async def get_chat_history(self, user_id: int, thread_id: UUID) -> ChatHistoryResponse:
        # 1.校验当前会话是否属于当前用户
        await self.repository.required_owner(user_id, thread_id)
        # 2.查询会话历史
        config = {"configurable": {"thread_id": str(thread_id)}}
        state_snapshot = await self.agent.aget_state(config)

        # 3.封装历史消息
        # 附加消息
        info = state_snapshot.values.get("additional_info", {})
        messages = []
        for message in state_snapshot.values.get("messages", []):
            # 判断类型，决定role
            if isinstance(message, HumanMessage):
                role = "user"
            elif isinstance(message, AIMessage) and not message.tool_calls:
                role = "assistant"
            else:
                continue

            # message.content 可能是字符串也可能是列表，使用封装好的message.text，统一转成字符串
            if message.text:
                # 根据id获取附加的产品列表、引用条款等数据
                extra = info.get(message.id)
                content = message.text
                if role == "assistant":
                    # 校验生成文本和引用数据
                    content = checked_text(content, (extra or {}).get("clause_sources", {}))
                messages.append(
                    ChatMessageResponse(
                        id=message.id,
                        role=role,
                        content=content,
                        additional_info=extra,
                    )
                )

        return ChatHistoryResponse(
            thread_id=thread_id,
            messages=messages,
            interrupt=pending_interrupt(state_snapshot),
        )
