from decimal import Decimal

from langchain.tools import ToolRuntime, tool
from langchain_core.messages import ToolMessage
from langgraph.types import interrupt

from app.core.exceptions import ApplicationError
from app.infra.database import AsyncSessionFactory
from app.modules.insurance_plan.schemas import InsurancePlanCreate, InsurancePlanResponse
from app.modules.insurance_plan.service import InsurancePlanService
from app.modules.product.schemas import ProductResponse
from app.modules.product.service import ProductService
from app.rag import get_retriever

from .context import InsuranceAgentContext
from .events import publish


# 返回格式：
# content	提供给语言模型处理的工具结果
# artifact	提供给程序使用的结构化附加数据，可以作为 ToolMessage 的 artifact 保存到状态中，用于构建前端产品卡片
@tool(response_format="content_and_artifact", parse_docstring=True)
async def query_candidate_products(
    categories: list[str],
    premium_min: Decimal | None = None,
    limit_per_category: int = 5,
):
    """
    用户咨询或需要推荐保险产品时，按险种和最低保费筛选在售产品。
    返回的产品 ID 可用于检索条款和生成方案。最低保费仅供筛选，不能当作个人报价。

    Args:
        categories: 险种列表，可选 medical（医疗险）、critical_illness（重疾险）、life（寿险）、accident（意外险）。
        premium_min: 只返回最低保费严格低于该金额（元）的产品，省略时不限保费。
        limit_per_category: 每个险种最多返回的产品数，默认 5，按最低保费从低到高排列。
    """

    async with AsyncSessionFactory() as session:
        # 调用数据库查询候选产品集合
        products = await ProductService(session).list_candidates(categories, premium_min, limit_per_category)
        # 转成json格式
        cards = [
            ProductResponse.model_validate(product).model_dump(mode="json", exclude={"status"})
            for product in products
        ]
    return cards, publish({"candidate_products": cards})


@tool(response_format="content_and_artifact", parse_docstring=True)
async def retrieve_insurance_clause(
    query: str,
    product_id: int,
    runtime: ToolRuntime[InsuranceAgentContext],
    k: int = 3,
):
    """
    用户询问保障范围、免责条款、等待期或赔付条件时，检索指定产品的条款原文。
    回答时标注本轮返回的引用编号，如 [ref-001]。依据不足时应明确告知用户。

    Args:
        query: 需要核实的具体问题，例如“住院医疗的免赔额是多少”。
        product_id: 候选产品的 id 或保单中的 product_id。
        k: 检索的子片段数量，默认 3。合并同一段落下的片段后，返回的条款数可能更少。
    """
    chunks = await get_retriever().retrieve(query, k, product_id)
    if not chunks:
        return "未检索到该产品的相关条款，请明确告知用户依据不足。", None

    # 生成前端展示的引用编号
    sources = {}
    ids = runtime.context.source_ids
    for chunk in chunks:
        # setdefault()：
        # 如果key存在返回原值
        # 不存在插入默认值并返回
        source_id = ids.setdefault(chunk.id, f"ref-{len(ids) + 1:03d}")
        # 构建引用数据
        sources[source_id] = {
            "source_id": source_id,
            "product_id": chunk.product_id,
            "document_name": chunk.clause_name,
            "section_path": chunk.section_path,
            "clause_no": None,
            "content": chunk.content,
            "score": None,
        }
    return sources, publish({"clause_sources": sources})


# return_direct=True：返回后直接结束智能体流程
@tool(return_direct=True, response_format="content_and_artifact", parse_docstring=True)
async def save_insurance_plan(
    plan: InsurancePlanCreate,
    runtime: ToolRuntime[InsuranceAgentContext],
):
    """
    生成或调整保险方案时，单独调用此工具提交预览，等待用户确认。
    先明确被保人情况、保障需求和预算，仅使用 query_candidate_products 返回的产品。
    用户同意后才会尝试保存为当前方案，拒绝则不保存。以工具返回的结果为准。

    Args:
        plan: 完整方案，包含名称、摘要、被保人画像、预算说明和产品列表。
            每款产品都需填写推荐理由和年缴预算，调整方案时须保留已投保的产品。
    """
    # 该工具涉及到中断人工确认操作，只允许单工具调用
    messages = runtime.state["messages"]
    if len(messages[-1].tool_calls) != 1:
        return "请单独提交一份保险方案。", None
    # 获取所有已经查询过的候选产品
    candidates = {
        product["id"]
        for message in messages
        if isinstance(message, ToolMessage)
        and message.name == "query_candidate_products"
        and message.artifact
        for product in message.artifact["candidate_products"]
    }
    # 防止幻觉伪造产品id
    if any(item.product_id not in candidates for item in plan.items):
        return "尚未核实方案中的候选产品，请先查询产品。", None
    # 检验方案完整性
    if not plan.insured_profile or any(
        i.annual_premium_budget is None or not i.recommendation_reason for i in plan.items
    ):
        return "请补充被保人情况、保障需求和预算，方便我完善推荐方案。", None

    # 生成保险方案预览
    user_id = runtime.context.user_id
    try:
        async with AsyncSessionFactory() as session:
            draft, version = await InsurancePlanService(session).preview(user_id, plan)

        # 执行暂停，发起人工确认请求
        decision = interrupt(
            {
                "plan": draft.model_dump(mode="json"),
                "version": version,
                "confirm_info": "确认将此方案保存为当前保险方案吗？",
                "action": ["approve", "reject"],
            }
        )
        # interrupt返回resume数据，然后继续执行：
        # graph_input = Command(
        #     resume={
        #         **decision.model_dump(),
        #         "confirmation_id": pending.confirmation_id,
        #         "version": pending.version,
        #     }
        # )

        if decision["action"] == "reject":
            return (
                f"方案未保存。已收到调整意见：{decision['reject_reason']}。请告诉我接下来想怎样调整。",
                None,
            )

        async with AsyncSessionFactory() as session:
            # 同意则保存当前方案到数据库
            saved = await InsurancePlanService(session).save_current(
                user_id, plan, decision["confirmation_id"], decision["version"]
            )
            result = InsurancePlanResponse.model_validate(saved)
    except ApplicationError as exc:
        return f"方案未保存。{exc.message}", None

    cards = []
    for item in result.items:
        card = item.product.model_dump(mode="json")
        card.update(item.model_dump(mode="json", exclude={"product"}))
        cards.append(card)
    return f"已保存《{result.plan_name}》，方案编号为 {result.id}。", publish({"plan_items": cards})
