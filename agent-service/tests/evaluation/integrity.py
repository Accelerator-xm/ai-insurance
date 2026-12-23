"""用内存替身注入单边写入失败，直接执行项目的入库和检索代码。"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.agents.events import checked_text, collect_info
from app.rag.pipeline import RAGPipeline
from app.rag.retriever import ParentChunkRetriever


def references():
    source = {"ref-001": {"product_id": 2, "content": "等待期为180日"}}
    wrong = "等待期为90日[ref-001]"
    missing = "请查看[ref-002]"
    state = {
        "messages": [
            HumanMessage("上一轮"),
            ToolMessage("旧", tool_call_id="a", artifact={"clause_sources": source}),
            AIMessage("旧回答", id="old"),
            HumanMessage("本轮"),
            ToolMessage("新", tool_call_id="b", artifact={"clause_sources": {"ref-002": {}}}),
            AIMessage("新回答", id="new"),
        ]
    }
    info = collect_info(state)["additional_info"]["new"]
    return {
        "unknown_id_blocked": checked_text(missing, source) != missing,
        "incorrect_fact_blocked": checked_text(wrong, source) != wrong,
        "previous_turn_isolated": list(info["clause_sources"]) == ["ref-002"],
    }


async def recovery():
    product = SimpleNamespace(id=2, clause_name="测试条款.pdf")
    store = Mock()
    store.client.has_collection.return_value = True
    children, parents = [], {}

    def insert(chunks):
        children.extend(chunks)

    def commit(pid, chunks):
        parents.clear()
        parents.update({str(p.id): p for p in chunks})

    store.delete.side_effect = lambda **kwargs: children.clear()
    store.add_documents.side_effect = insert
    store.asimilarity_search = AsyncMock(side_effect=lambda *args, **kwargs: children)
    with patch("app.rag.pipeline.MinerU"), patch("app.rag.pipeline.init_llm"):
        pipeline = RAGPipeline(store)
    pipeline._parse_and_optimize = Mock(return_value="# 保险责任\n等待期为180日")
    pipeline._save_parent_chunks = AsyncMock(side_effect=commit)
    await pipeline.ingest(product)
    first = set(parents)
    pipeline._save_parent_chunks.side_effect = RuntimeError("模拟父块事务回滚")
    try:
        await pipeline.ingest(product)
    except RuntimeError as exc:
        assert str(exc) == "模拟父块事务回滚"
    orphan = children[0].metadata["parent_id"] not in parents
    retriever = ParentChunkRetriever(store)
    with (
        patch("app.rag.retriever.AsyncSessionFactory"),
        patch("app.rag.retriever.ParentChunkRepository") as repo,
    ):
        repo.return_value.query_by_ids = AsyncMock(
            side_effect=lambda ids: [parents[i] for i in ids if i in parents]
        )
        broken = await retriever.retrieve("等多久", 3, 2)
        unchanged = set(parents) == first
        pipeline._save_parent_chunks.side_effect = commit
        await pipeline.ingest(product)
        restored = await retriever.retrieve("等多久", 3, 2)
        retry_ok = (
            len(restored) == len(parents) == len(children) == 1
            and restored[0].content == "等待期为180日"
            and restored[0].product_id == product.id
        )
        parents[children[0].metadata["parent_id"]].product_id = 3
        wrong = await retriever.retrieve("等多久", 3, 2)
    return {
        "old_parent_preserved": unchanged,
        "no_orphan_after_failure": not orphan,
        "missing_parent_filtered": None not in broken,
        "retry_restored": retry_ok,
        "wrong_product_filtered": not wrong,
    }
