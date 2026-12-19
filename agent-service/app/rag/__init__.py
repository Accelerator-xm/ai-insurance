from functools import cache

from app.core.config import settings

@cache
def get_retriever():
    """首次查询条款时再连接向量库。"""
    from langchain_milvus import BM25BuiltInFunction, Milvus
    from langchain_ollama import OllamaEmbeddings

    from .retriever import ParentChunkRetriever

    # 1.初始化向量模型
    embeddings = OllamaEmbeddings(
        model="qwen3-embedding:0.6b",  # 性价比高的模型
        dimensions=1024  # 可选：减少维度以节省存储
    )

    # 2、初始化 VectorStore，会自动创建Collection
    vector_store = Milvus(
        embedding_function=embeddings,
        collection_name="insurance_collection",
        builtin_function=BM25BuiltInFunction(analyzer_params={"type": "chinese"}),
        vector_field=["dense", "sparse"],
        connection_args={"uri": settings.rag.milvus_url},
        auto_id=True,
    )

    # 3.创建Retriever
    return ParentChunkRetriever(vector_store)


def close_rag() -> None:
    if get_retriever.cache_info().currsize:
        get_retriever().close()
        get_retriever.cache_clear()
