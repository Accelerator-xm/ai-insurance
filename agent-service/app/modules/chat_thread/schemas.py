from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field

from app.agents.schemas import PlanInterrupt
from app.common.schemas import BaseSchema


class ChatThreadRename(BaseSchema):
    """重命名会话"""

    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)


class ChatThreadCreate(ChatThreadRename):
    """创建会话请求"""

    title: str = Field(default="新会话", min_length=1, max_length=200)


class ChatThreadResponse(BaseSchema):
    """会话响应"""

    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ChatMessageResponse(BaseSchema):
    """用户可见的历史消息和附加信息"""

    id: str | None
    role: Literal["user", "assistant"]
    content: str
    additional_info: dict | None = None


class ChatHistoryResponse(BaseSchema):
    """会话历史和待确认方案"""

    thread_id: UUID
    messages: list[ChatMessageResponse]
    interrupt: PlanInterrupt | None = None
