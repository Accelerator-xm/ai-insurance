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


@tool(response_format="content_and_artifact", parse_docstring=True)
async def query_policies(runtime: ToolRuntime[InsuranceAgentContext], policy_id: UUID | None = None):
    """
    查询本人的保单列表或指定保单详情。可根据保单号定位保单，再用返回的 id 查询理赔。

    Args:
        policy_id: 保单记录的 id（UUID），省略时返回所有状态的保单。
    """
    async with AsyncSessionFactory() as session:
        service = PolicyService(session)
        user_id = runtime.context.user_id
        if policy_id:
            # 获取具体保单
            policies = [await service.get_policy(user_id, policy_id)]
        else:
            # 获取所有状态的保单
            policies = await service.list_policies(user_id, "all")
        cards = [policy.model_dump(mode="json") for policy in policies]
        return cards, publish({"policies": cards})


@tool(parse_docstring=True)
async def query_claims(
    runtime: ToolRuntime[InsuranceAgentContext],
    policy_id: UUID | None = None,
    claim_id: UUID | None = None,
):
    """
    用户询问理赔进度或支付情况时，查询本人的理赔记录及状态说明。
    省略两个参数时返回全部记录，同时提供时仅按 claim_id 查询单个案件。

    Args:
        policy_id: query_policies 返回的保单 id（UUID），用于列出该保单下的理赔记录。
        claim_id: 理赔记录的 id（UUID），用于查看案件详情，请勿传入案件编号 claim_number。
    """
    async with AsyncSessionFactory() as session:
        service = ClaimService(session)
        user_id = runtime.context.user_id
        if claim_id:
            # 查询指定理赔案件
            claim = await service.get_claim(user_id, claim_id)
            return claim.model_dump(mode="json")
        # 查询指定保单下的理赔记录或本人的全部理赔记录
        claims = await service.list_claims(user_id, policy_id)
        return [claim.model_dump(mode="json") for claim in claims]


@tool(parse_docstring=True)
async def query_claim_guide(policy_id: UUID, runtime: ToolRuntime[InsuranceAgentContext]):
    """
    用户咨询如何办理理赔时，查询指定保单的材料清单、办理步骤和注意事项。
    返回的 download_uri 是申请表下载地址。此工具不会提交理赔申请。

    Args:
        policy_id: query_policies 返回的保单 id（UUID）。无法确定保单时先请用户选择。
    """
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
