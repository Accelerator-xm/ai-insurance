from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from app.modules.auth.router import CurrentUser

from .schema import ChatRequest
from .service import ChatService

router = APIRouter(prefix="/api/v1/chat", tags=["智能对话"])

# 对话历史由langchain完成持久化，因此不需要model和数据库操作层

async def prepare_chat(
    request: Request,
    body: ChatRequest,
    user_id: CurrentUser,
    session: AsyncSession = Depends(get_session),
) -> AsyncIterator[ServerSentEvent]:
    # 在开始 SSE 响应前完成归属、并发和决策校验
    # 一旦SSE响应已经开始发送，响应头和状态码就已经确定，后续异常不能像普通请求一样修改响应状态
    # 因此需要提前完成校验
    service = ChatService(session, request.app.state.agent)
    return await service.prepare(user_id, body)

# Server-Sent Events（sse, 服务器发送事件）两步走：
# 1.响应类型response_class=EventSourceResponse，标记响应格式是event_stream格式
# 2.返回值必须用ServerSentEvent包装

@router.post("", response_class=EventSourceResponse)
async def chat(stream=Depends(prepare_chat)) -> AsyncIterator[ServerSentEvent]:
    """发送消息或提交方案确认结果"""
    async for event in stream:
        yield event
