import re
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.config import get_stream_writer
from langgraph.types import StateSnapshot

from .schemas import InsuranceAgentState, PlanInterrupt


def publish(info: dict) -> dict:
    """同一份数据用于实时卡片和 ToolMessage 的历史快照。"""
    # 将结构化业务信息作为自定义事件发送给 Agent 事件流
    get_stream_writer()({"type": "additional_info", "data": info})
    # 返回同一份信息，使其同时成为工具的 artifact
    return info


def merge_info(target: dict, info: dict) -> None:
    """合并工具执行结果"""
    for key, values in info.items():
        # 引用来源用字典去重
        if key == "clause_sources":
            target.setdefault(key, {}).update(values)
        else:
            # 列表通过id去重：先转字典再去重
            items = {item["id"]: item for item in target.get(key, [])}
            items.update({item["id"]: item for item in values})
            target[key] = list(items.values())


def collect_info(state: InsuranceAgentState) -> dict:
    """
    将必要的工具结果转换成AIMessage
    只把本轮工具结果绑定到随后可展示的回复，中断恢复时沿用检查点中的工具结果。
    """
    messages = state["messages"]
    # 获取最近用户消息的下标
    start = next(i for i in reversed(range(len(messages))) if isinstance(messages[i], HumanMessage))
    pending = {}
    by_message = {}
    for message in messages[start + 1 :]:
        if isinstance(message, ToolMessage) and message.artifact:
            merge_info(pending, message.artifact)
        if isinstance(message, AIMessage) and not message.tool_calls and message.text and pending:
            # 将pending绑定到AIMessage
            by_message[message.id] = pending
            pending = {}

    # 保险顾问执行保存方案工具后会直接结束，导致最后一条时工具消息
    last = messages[-1]
    if isinstance(last, ToolMessage) and last.name == "save_insurance_plan":
        # 保存工具直接返回数据库结果，避免二次模型调用改写确认结果
        text = last.text if last.status == "success" else "方案参数不完整，未保存。请补充被保人情况和预算。"
        # 将工具返回结果构造成AIMessage
        reply = AIMessage(content=text, id=str(uuid4()))
        return {"messages": [reply], "additional_info": {reply.id: pending}}

    # 更新主图状态
    return {"additional_info": by_message}


def checked_text(text: str, sources: dict) -> str:
    """
    检查生成文本引用有效性
    避免在页面展示无法回查的条款引用
    """
    # 从助手回答中提取编号
    refs = re.findall(r"\[(ref-[^\]]+)\]", text)
    # 检查编号是否有对应引文
    if any(ref not in sources for ref in refs):
        return "无法核实本次回答引用的条款，请指定产品和条款后重新查询。"
    return text


def pending_interrupt(snapshot: StateSnapshot) -> PlanInterrupt | None:
    """用检查点中的中断 ID 标识当前待确认方案"""
    if not snapshot.interrupts:
        return None
    # LangGraph 状态快照中取得的中断 ID
    task = snapshot.interrupts[0]
    return PlanInterrupt(confirmation_id=task.id, **task.value)
