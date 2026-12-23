"""运行项目意图路由和 LangGraph。使用负数测试用户和内存检查点，不确认写操作。"""

import asyncio
import csv
import re
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

from langchain_core.messages import HumanMessage, ToolMessage
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from pymilvus import Function, FunctionType

from app.agents.context import InsuranceAgentContext
from app.agents.events import checked_text
from app.agents.intent_router import IntentRouter, match_social_intent
from app.agents.orchestrator import init_insurance_agent
from app.infra.database import close_database
from app.rag import close_rag

from .corpus import ANSWER, RESULTS, cases, normalize, save

LOCAL = "qwen3.5:0.8b"
# 一款产品一道，固定在看模型输出之前。正则只检查关键事实，另存模型原文供复核。
ANSWERS = {
    "01": "180",
    "07": "四次|4次",
    "11": "90",
    "16": "20年|二十年",
    "22": "30%",
    "26": "经济舱",
    "34": "60",
    "37": "15",
    "42": "6个月|六个月",
    "46": "15",
    "51": "30",
    "56": "18个月",
}


def route_eval(router):
    rows = []
    with (ANSWER / "routes.csv").open(encoding="utf8") as file:
        for row in csv.DictReader(file):
            query = row["query"]
            rule = match_social_intent(query)
            start = perf_counter()
            decision = router.route(query, row["context"])
            predicted = "chitchat" if isinstance(decision, str) else decision.intent
            failed = getattr(decision, "reason", "") == "意图识别出现异常"
            rows.append(
                {
                    **row,
                    "actual": "error" if failed else predicted,
                    "rule": bool(rule),
                    "ms": round(1000 * (perf_counter() - start)),
                }
            )
            print(query, rows[-1]["actual"])
    return rows


async def graph_eval():
    import psycopg

    from app.core.config import settings

    with psycopg.connect(settings.db.checkpoint_url) as conn:
        products = dict(conn.execute("SELECT id,name FROM products").fetchall())
    graph = await init_insurance_agent(InMemorySaver())
    rows = []
    for case in cases():
        key, pid = case["id"], case["product_id"]
        if key not in ANSWERS:
            continue
        query = f"我想了解{products[pid]}（产品ID {pid}）的条款。{case['query']}请引用条款。"
        row = {
            "id": key,
            "query": query,
            "error": "",
            "calls": [],
            "route": "",
            "answer": "",
            "refs_valid": False,
            "supported": False,
            "fact": False,
        }
        start = perf_counter()
        try:
            result = await asyncio.wait_for(
                graph.ainvoke(
                    {"messages": [HumanMessage(query)]},
                    {"configurable": {"thread_id": uuid4().hex}, "recursion_limit": 12},
                    context=InsuranceAgentContext(user_id=-1),
                ),
                timeout=120,
            )
            messages = result["messages"]
            row["route"] = result.get("active_workflow")
            row["calls"] = [m.name for m in messages if isinstance(m, ToolMessage)]
            reply = messages[-1]
            sources = result.get("additional_info", {}).get(reply.id, {}).get("clause_sources", {})
            refs = re.findall(r"\[(ref-[^\]]+)\]", reply.text)
            row["answer"] = checked_text(reply.text, sources)
            row["cited"] = {r: sources[r]["section_path"] for r in refs if r in sources}
            row["refs_valid"] = bool(refs) and all(
                r in sources and sources[r]["product_id"] == pid for r in refs
            )
            row["supported"] = row["refs_valid"] and all(
                any(phrase in normalize(sources[r]["content"]) for r in refs) for phrase in case["evidence"]
            )
            row["fact"] = bool(re.search(ANSWERS[key], row["answer"].replace(" ", "")))
        except (TimeoutError, GraphRecursionError) as exc:
            row["error"] = type(exc).__name__
        row["ms"] = round(1000 * (perf_counter() - start))
        print(key, row["route"], row["calls"], row["error"], row["ms"])
        rows.append(row)
    await close_database()
    close_rag()
    return rows


def run(local=True):
    if local:

        def model():
            return ChatOllama(
                model=LOCAL, temperature=0, seed=42, reasoning=False, num_ctx=8192, num_predict=512
            )

        with (
            patch("app.agents.intent_router.init_llm", model),
            patch("app.agents.insurance_advisor.init_llm", model),
            patch("app.agents.chitchat.init_llm", model),
            patch(
                "app.rag.retriever.create_cross_encoder_ranker",
                return_value=Function(
                    name="eval_rrf",
                    input_field_names=[],
                    function_type=FunctionType.RERANK,
                    params={"reranker": "rrf", "k": 60},
                ),
            ),
        ):
            router = IntentRouter()
            with patch("app.agents.orchestrator.router", router):
                save(RESULTS / "routes.json", route_eval(router))
                save(RESULTS / "agent.json", asyncio.run(graph_eval()))
    else:
        save(RESULTS / "routes_project.json", route_eval(IntentRouter()))
        save(RESULTS / "agent_project.json", asyncio.run(graph_eval()))
