from collections.abc import AsyncIterator
from datetime import UTC, datetime

from fastapi.sse import ServerSentEvent
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.context import InsuranceAgentContext
from app.agents.events import checked_text, pending_interrupt
from app.core.exceptions import ApplicationError
from app.core.logging import get_logger
from app.modules.chat_thread.models import ChatThread
from app.modules.chat_thread.repository import ChatThreadRepository

from .schema import ChatRequest

logger = get_logger(__name__)


class ChatService:
    def __init__(self, session: AsyncSession, agent: CompiledStateGraph):
        self.session = session
        self.agent = agent
        self.repository = ChatThreadRepository(session)

    async def prepare(self, user_id: int, request: ChatRequest) -> AsyncIterator[ServerSentEvent]:
        """打开响应流前校验会话归属和待确认方案"""
        # 校验会话归属
        thread = await self.repository.required_owner(user_id, request.thread_id, lock=True)

        # 告诉LangGraph当前请求处于哪一个会话上下文
        config = {"configurable": {"thread_id": str(thread.id)}}
        # 获取会话快照
        snapshot = await self.agent.aget_state(config)
        # 是否存在待处理的方案确认中断
        pending = pending_interrupt(snapshot)
        
        # 构造输入
        ## 待确认中断
        decision = request.decision
        if decision:
            if not pending:
                # 防止重复请求
                raise ApplicationError(409, "NO_PENDING_PLAN", "没有待确认的方案")
            # 兼容首次只传 action 的请求，后续确认须明确id
            # 是否调用过保存方案
            previous = any(
                isinstance(m, ToolMessage) and m.name == "save_insurance_plan"
                for m in snapshot.values.get("messages", [])
            )
            # 防止确认旧方案：调用过保存方案或者确认请求里有id，则需要核对confirmation_id
            needs_id = previous or decision.confirmation_id is not None
            # confirmation_id
            if needs_id and decision.confirmation_id != pending.confirmation_id:
                raise ApplicationError(409, "STALE_CONFIRMATION", "确认已过期，请刷新方案")
            
            # 图路由：resume 恢复暂停的图并传入恢复所需的数据
            graph_input = Command(
                resume={
                    **decision.model_dump(),
                    "confirmation_id": pending.confirmation_id,
                    "version": pending.version,
                }
            )
        ## 文本提问：对话框发送的message
        else:
            if pending:
                # 生成方案后中断暂停，不允许存在待确认方案时直接开始一轮普通对话
                raise ApplicationError(409, "PLAN_PENDING", "请先确认或拒绝当前方案")
            graph_input = {"messages": [HumanMessage(request.message)]}

        return self.chat_stream(thread, graph_input, config, InsuranceAgentContext(user_id))

    async def chat_stream(
        self,
        thread: ChatThread,
        graph_input: dict | Command,
        config: dict,
        context: InsuranceAgentContext,
    ) -> AsyncIterator[ServerSentEvent]:
        """
        实现Agent流式对话
        发送本轮回复、待确认方案及结束事件
        """
        try:
            stream = await self.agent.astream_events(graph_input, config, context=context, version="v3")
            has_text = False
            # 文本消息
            async with stream:
                async for event in response_events(stream):
                    if event.event == "message":
                        has_text = True
                    yield event
            # 待确认中断
            # 如果有中断返回待确认表，否则返回None
            pending = pending_interrupt(await self.agent.aget_state(config))
            
            if not pending and not has_text:
                raise RuntimeError("未收到有效的模型回复")
            
            thread.updated_at = datetime.now(UTC)
            await self.session.commit()
            
            # 返回待确认事件
            if pending:
                yield ServerSentEvent(event="interrupt", data=[pending.model_dump(mode="json")])
            # 返回done完成响应
            yield ServerSentEvent(event="done", data={"thread_id": str(thread.id), "finish_reason": "stop"})
        
        # 异常处理
        except Exception as exc:
            # 记录异常日志
            logger.exception("对话执行失败", thread_id=config["configurable"]["thread_id"])
            # 回滚
            await self.session.rollback()
            # 异常类型
            error = {"code": "CHAT_ERROR", "message": "对话未完成，请检查历史记录后重试"}
            if isinstance(exc, ApplicationError):
                error = {"code": exc.code, "message": exc.message}
            # 发送SSE error事件
            yield ServerSentEvent(event="error", data=error)


async def response_events(stream) -> AsyncIterator[ServerSentEvent]:
    """
    事件解析，过滤出前端展示的内容
    解析主图和子图的消息，隐藏路由输出和工具调用
    """
    # 保险条款引用来源
    sources = {}
    # 已完成的助手回答
    replies = []
    # 收集正在生成的文本片段
    chunks = []
    # 判断当前消息是否为工具调用
    tool_call = False

    # 获取原始事件数据
    async for event in stream:
        data = event["params"]["data"]
        
        # 自定义事件，展示条款引用，直接返回
        if event["method"] == "custom" and data.get("type") == "additional_info":
            sources.update(data["data"].get("clause_sources", {}))
            yield ServerSentEvent(event="additional_info", data=data["data"])
        
        # 只让消息类型事件进入后续文本解析流程
        if event["method"] != "messages":
            continue
        message, metadata = data
        # 智能体存在多个节点，设置了nostream的不展示给用户
        if "nostream" in metadata.get("tags", []):
            continue
        # 保存ai回复，不包含工具调用内容
        if isinstance(message, AIMessage) and message.text and not message.tool_calls:
            # 字符串列表
            replies.append([message.text])
        
        # 处理字典消息事件
        if not isinstance(message, dict):
            continue
        # 支持调用工具的模型先返回文本再返回工具参数
        if message["event"] == "message-start":
            # 重置当前消息的临时缓存和工具调用标记
            chunks = []
            tool_call = False
        # 检测到工具调用
        if message.get("content", {}).get("type") == "tool_call":
            # 表示这条消息包含工具调用
            tool_call = True
        
        # 两种流式输出
        text = message.get("delta", {}).get("text")
        # 闲聊节点实时传输
        if text and metadata.get("langgraph_node") == "chitchat":
            yield ServerSentEvent(event="message", data=text)
        # 保险业务问答先缓存
        elif text:
            chunks.append(text)
        # 消息结束时将片段保存到replies
        if message["event"] == "message-finish" and not tool_call:
            replies.append(chunks)

    # 主图已将引用和卡片写入检查点，此时刷新也能看到对应回复
    for chunks in replies:
        answer = "".join(chunks)
        # 将完整回答与条款引用一起处理，然后发送给前端
        checked = checked_text(answer, sources)
        if checked != answer:
            chunks = [checked]
        for chunk in chunks:
            yield ServerSentEvent(event="message", data=chunk)
