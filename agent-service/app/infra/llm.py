from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from app.core.config import settings


def init_llm(*, max_tokens: int | None = None) -> BaseChatModel:
    """初始化 DashScope 对话模型，默认关闭深度思考。"""
    return init_chat_model(
        settings.llm.dashscope_name,
        model_provider="openai",
        api_key=settings.llm.dashscope_api_key,
        base_url=settings.llm.dashscope_base_url,
        extra_body={"thinking": {"type": "disabled"}},
        max_tokens=max_tokens,
    )
