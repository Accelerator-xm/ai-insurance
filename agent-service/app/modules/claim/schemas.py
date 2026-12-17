from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import computed_field

from app.common.schemas import BaseSchema

STATUS_MESSAGES = {
    "submitted": "已提交，等待受理",
    "reviewing": "保险公司正在审核材料，可能要求补充资料，尚未支付",
    "approved": "审核已通过，等待支付",
    "rejected": "审核未通过，请联系承保公司了解原因",
    "paid": "保险公司已支付，请核对收款账户",
}


class PolicySummary(BaseSchema):
    """理赔记录关联的保单摘要"""
    # 简化版PolicyResponse
    id: UUID
    policy_number: str
    product_id: int


class ClaimResponse(BaseSchema):
    """理赔记录"""

    id: UUID
    user_id: int
    policy_id: UUID | None
    claim_number: str | None
    claim_type: str
    amount: Decimal | None
    description: str | None
    status: str
    submitted_at: datetime
    updated_at: datetime
    policy: PolicySummary | None

    @computed_field
    @property
    def status_message(self) -> str:
        return STATUS_MESSAGES[self.status]


class ClaimStep(BaseSchema):
    """理赔步骤"""
    title: str
    description: str


class ClaimMaterial(BaseSchema):
    """理赔材料"""
    name: str
    required: bool
    remark: str


class ClaimGuideResponse(BaseSchema):
    """指定保单的理赔办理指引"""

    policy_id: UUID
    product_id: int
    product_name: str
    download_uri: str
    steps: list[ClaimStep]
    materials: list[ClaimMaterial]
    notes: list[str]
