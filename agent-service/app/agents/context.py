from dataclasses import dataclass, field
from uuid import UUID


@dataclass(frozen=True)
class InsuranceAgentContext:
    # 防止工具越权访问其他用户资源
    user_id: int
    # 一次对话内多个检索工具共享编号，跨请求不共享
    source_ids: dict[UUID, str] = field(default_factory=dict)
