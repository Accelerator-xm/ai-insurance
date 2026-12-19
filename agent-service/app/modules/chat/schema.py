from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from app.common.schemas import BaseSchema


class Decision(BaseSchema):
    """用户对待保存方案的确认或调整意见"""

    # extra="forbid"禁止传入未声明字段
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    # 确认和拒绝
    action: Literal["approve", "reject"]
    confirmation_id: str | None = None
    # 拒绝原因
    reject_reason: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def check_reason(self):
        if self.action == "reject" and not self.reject_reason:
            raise ValueError("请填写调整原因")
        return self


class ChatRequest(BaseSchema):
    """发送普通消息或恢复待确认的对话"""

    model_config = ConfigDict(str_strip_whitespace=True)

    thread_id: UUID
    # 用户消息可以为空
    message: str | None = Field(default=None, min_length=1)
    # 待确认方案决定
    decision: Decision | None = None
    # 预留字段，暂时只为{}
    payload: dict = Field(default_factory=dict, max_length=0)

    @model_validator(mode="after")
    def check_input(self):
        # message和decision 有且只有一个
        # 异或操作
        if (self.message is None) == (self.decision is None):
            raise ValueError("请单独提交消息或确认决定")
        return self
