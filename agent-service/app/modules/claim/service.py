from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ApplicationError
from app.modules.policy.service import PolicyService

from .repository import ClaimRepository
from .schemas import ClaimGuideResponse, ClaimMaterial, ClaimResponse, ClaimStep

MATERIALS = {
    "medical": ("病历、费用清单和发票", "用于核对就诊情况和医疗支出"),
    "accident": ("事故证明及就诊记录", "用于说明事故经过和受伤情况"),
    "critical_illness": ("诊断证明和检查报告", "用于核对诊断及相关检查结果"),
    "life": ("身故证明和受益人关系证明", "申请身故保险金时用于核实事故和受益人身份"),
}


class ClaimService:
    def __init__(self, session: AsyncSession):
        self.repository = ClaimRepository(session)
        self.policies = PolicyService(session)

    async def list_claims(
        self,
        user_id: int,
        policy_id: UUID | None = None,
        status: str | None = None,
    ) -> list[ClaimResponse]:
        """按保单和理赔状态查询用户的理赔记录"""
        
        if policy_id:
            # 先查询一次保单，不存在直接抛出异常
            await self.policies.get_policy(user_id, policy_id)
        # 按保单和理赔状态查询用户的理赔列表
        claims = await self.repository.list_by_user(user_id, policy_id, status)
        return [ClaimResponse.model_validate(claim) for claim in claims]

    async def get_claim(self, user_id: int, claim_id: UUID) -> ClaimResponse:
        """获取理赔记录详情"""
        claim = await self.repository.find(user_id, claim_id)
        if not claim:
            raise ApplicationError(404, "CLAIM_NOT_FOUND", "理赔记录不存在")
        return ClaimResponse.model_validate(claim)

    async def get_guide(self, user_id: int, policy_id: UUID) -> ClaimGuideResponse:
        """根据保单险种生成理赔指引"""
        # 获取保单
        policy = await self.policies.get_policy(user_id, policy_id)
        # 获取产品：投保时的产品数据
        product = policy.product
        # 理赔所需材料说明
        name, remark = MATERIALS[product.category]
        # 生成指引：教学模拟指引
        return ClaimGuideResponse(
            policy_id=policy.id,
            product_id=policy.product_id,
            product_name=product.name,
            download_uri="/api/v1/claim-guides/application-form",
            steps=[
                ClaimStep(title="联系承保公司", description=f"向{product.insurer}报案并核对保单。"),
                ClaimStep(title="准备材料", description="按出险情况准备申请书和相关证明。"),
                ClaimStep(title="提交并跟进", description="通过承保公司指定渠道提交，留存案件号查询进度。"),
            ],
            materials=[
                ClaimMaterial(name="理赔申请书", required=True, remark="可下载教学版申请表参考填写"),
                ClaimMaterial(name=name, required=False, remark=remark),
            ],
            notes=[
                "仅提供险种通用教学指引，具体材料、时效和结论以承保公司要求为准。",
                "商城不直接受理、审核或支付理赔。",
            ],
        )
