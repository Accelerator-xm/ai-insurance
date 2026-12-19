from operator import or_
from typing import Annotated, Literal

from langgraph.graph import MessagesState
from pydantic import Field

from app.common.schemas import BaseSchema
from app.modules.insurance_plan.schemas import InsurancePlanPreview

# 路由意图常量
Intent = Literal[
    "chitchat",
    "recommendation_plan",
    "claim",
    "human_handoff",
    "fallback",
]


class RouteResult(BaseSchema):
    """意图识别结果"""

    intent: Intent = Field(description="本轮消息应该进入的工作流")
    reason: str = Field(description="判断该意图的理由")


class PlanInterrupt(BaseSchema):
    """待确认中断"""

    confirmation_id: str
    version: str
    plan: InsurancePlanPreview
    confirm_info: str
    action: list[Literal["approve", "reject"]]


class InsuranceAgentState(MessagesState):
    """保险顾问主Graph状态"""

    previous_workflow: Intent
    active_workflow: Intent
    # or 操作：相同key，新值覆盖旧值
    additional_info: Annotated[dict[str, dict], or_]
