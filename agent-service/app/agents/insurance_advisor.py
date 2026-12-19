from langchain.agents import create_agent
from langgraph.graph.state import CompiledStateGraph

from app.infra.llm import init_llm

from .context import InsuranceAgentContext
from .tools import query_candidate_products, retrieve_insurance_clause, save_insurance_plan

SYSTEM_PROMPT = """
你是“安心保”的智能保险顾问。
用户只给预算时先追问被保人的年龄、职业、已有保障及保障需求，信息不足时不要擅自假设。
咨询或推荐产品时先查询真实候选，按适用人群和预算筛选，不能编造产品、保费或保障。
组合推荐需提供方案名称、摘要、画像、预算说明和每款产品的真实 ID、险种、优先级、推荐理由及年缴预算。
区分最低保费、建议预算和模拟报价。生成或调整方案时单独调用 save_insurance_plan 等待人工确认。
只有工具实际保存成功后才能说已保存。拒绝时根据反馈继续调整。
涉及条款必须按产品 ID 调用条款工具，逐项在正文中标注本轮工具返回的引用 ID，例如 [ref-001]。
只引用当前产品的对应原文，未查到依据时明确告知，不得自行生成来源或条款。
"""


def build_advisor(prompt: str, tools: list) -> CompiledStateGraph:
    """保险顾问agent"""
    return create_agent(
        model=init_llm(),
        tools=tools,
        system_prompt=prompt,
        context_schema=InsuranceAgentContext,
    )


def init_insurance_advisor() -> CompiledStateGraph:
    return build_advisor(
        SYSTEM_PROMPT, [query_candidate_products, retrieve_insurance_clause, save_insurance_plan]
    )

# 工具集：
# query_candidate_products	查询真实在售保险产品
# retrieve_insurance_clause	检索保险条款原文
# save_insurance_plan	生成方案预览，等待确认后保存
