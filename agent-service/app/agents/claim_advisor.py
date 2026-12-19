from uuid import UUID

from langchain.tools import ToolRuntime, tool
from langgraph.graph.state import CompiledStateGraph

from app.infra.database import AsyncSessionFactory
from app.modules.claim.service import ClaimService
from app.modules.policy.service import PolicyService

from .context import InsuranceAgentContext
from .events import publish
from .insurance_advisor import build_advisor
from .tools import retrieve_insurance_clause

SYSTEM_PROMPT = """
你是安心保的理赔顾问，只能根据工具查询到的本人记录回答。
查询保单时调用 query_policies。询问理赔进度、到账情况时必须查询案件。
reviewing 仅代表材料审核中，approved 仅代表审核通过，paid 代表已支付，实际到账需用户核对。
有多张保单或多个案件且指代不明确时先列出编号请用户选择。没有记录就如实说明。
询问材料和办理步骤时根据保单查询指引，使用返回的 download_uri 给出 Markdown 申请表链接。
涉及条款时按保单产品 ID 检索，引用原文对应的 [ref-001] 等实际 ID，依据不足时明确说明。
仅提供指引，不得承诺赔付或声称已提交理赔。
"""


@tool(response_format="content_and_artifact")
async def query_policies(runtime: ToolRuntime[InsuranceAgentContext], policy_id: UUID | None = None):
    """查询本人全部保单或指定保单详情。"""
    async with AsyncSessionFactory() as session:
        service = PolicyService(session)
        user_id = runtime.context.user_id
        if policy_id:
            # 获取具体保单
            policies = [await service.get_policy(user_id, policy_id)]
        else:
            # 获取全部正在生效的保单
            policies = await service.list_policies(user_id, "all")
        cards = [policy.model_dump(mode="json") for policy in policies]
        return cards, publish({"policies": cards})


@tool
async def query_claims(
    runtime: ToolRuntime[InsuranceAgentContext],
    policy_id: UUID | None = None,
    claim_id: UUID | None = None,
):
    """查询本人理赔进度，可指定保单 ID 或理赔案件 ID。"""
    async with AsyncSessionFactory() as session:
        service = ClaimService(session)
        user_id = runtime.context.user_id
        if claim_id:
            # 具体理赔id信息
            claim = await service.get_claim(user_id, claim_id)
            return claim.model_dump(mode="json")
        # 获取指定保单或全部理赔条款
        claims = await service.list_claims(user_id, policy_id)
        return [claim.model_dump(mode="json") for claim in claims]


@tool
async def query_claim_guide(policy_id: UUID, runtime: ToolRuntime[InsuranceAgentContext]):
    """查询本人指定保单的理赔材料、办理流程和申请表地址。"""
    async with AsyncSessionFactory() as session:
        guide = await ClaimService(session).get_guide(runtime.context.user_id, policy_id)
        return guide.model_dump(mode="json")


def init_claim_advisor() -> CompiledStateGraph:
    return build_advisor(
        SYSTEM_PROMPT, [query_policies, query_claims, query_claim_guide, retrieve_insurance_clause]
    )

# 工具集：
# query_policies	查询用户保单
# query_claims	    查询理赔进度
# query_claim_guide	理赔办理指引
# retrieve_insurance_clause	检索保险条款