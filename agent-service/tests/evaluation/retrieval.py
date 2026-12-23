"""在原 Milvus 集合只读检索，另用本地交叉编码器比较重排效果。"""

from time import perf_counter

import numpy as np

from .corpus import CACHE, COLLECTION, cases, digest, embeddings, read, save, splits


def milvus_search(client, query, pid, vector):
    from pymilvus import AnnSearchRequest, RRFRanker

    requests, results = [], {}
    for field, data in [("dense", [vector.tolist()]), ("sparse", [query])]:
        condition = f"product_id == {pid}"
        request = AnnSearchRequest(data, field, {}, 10, expr=condition)
        requests.append(request)
        hits = client.search(COLLECTION, data=data, anns_field=field, filter=condition, limit=10)[0]
        results[field] = [hit["pk"] for hit in hits]
    hits = client.hybrid_search(COLLECTION, requests, RRFRanker(60), limit=10)[0]
    results["rrf"] = [hit["pk"] for hit in hits]
    return results


def retrieve():
    from pymilvus import MilvusClient

    from app.core.config import settings

    client = MilvusClient(uri=settings.rag.milvus_url)
    rows = cases()
    vectors = embeddings(row["query"] for row in rows)
    ranks = {}
    for row in rows:
        q = row["query"]
        ranks[row["id"]] = milvus_search(client, q, row["product_id"], vectors[digest(q)])
    client.close()
    save(CACHE / "milvus.json", ranks)
    print("Milvus 完成", len(ranks))
    embeddings(t for group in splits().values() for texts in group.values() for t in texts)


class Reranker:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(CACHE / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=512)
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        config = ort.SessionOptions()
        config.intra_op_num_threads = 6
        self.model = ort.InferenceSession(
            str(CACHE / "model_quantized.onnx"), sess_options=config, providers=["CPUExecutionProvider"]
        )

    def sort(self, query, texts):
        inputs = self.tokenizer.encode_batch([(query, t) for t in texts])
        scores = self.model.run(
            None,
            {
                "input_ids": np.array([t.ids for t in inputs], dtype=np.int64),
                "attention_mask": np.array([t.attention_mask for t in inputs], dtype=np.int64),
            },
        )[0].ravel()
        return np.argsort(-scores).tolist()


def rerank():
    children = {row["pk"]: row["text"] for row in read(CACHE / "children.json")}
    ranks = read(CACHE / "milvus.json")
    model = Reranker()
    for row in cases():
        group = ranks[row["id"]]
        ids = group["rrf"]
        start = perf_counter()
        order = model.sort(row["query"], [children[pk] for pk in ids])
        group["bge_ms"] = round((perf_counter() - start) * 1000, 1)
        group["bge"] = [ids[i] for i in order]
        print(row["id"], group["bge_ms"])
    save(CACHE / "ranks.json", ranks)


async def project():
    """显式选择时直接调用项目重排器，服务失败即停，不用替代结果补分。"""
    from app.infra.database import close_database
    from app.rag import close_rag, get_retriever

    from .corpus import RESULTS
    from .score import measure

    rows = []
    try:
        for case in cases():
            pid = case["product_id"]
            start = perf_counter()
            docs = await get_retriever().retrieve(case["query"], 3, pid)
            assert all(doc.product_id == pid for doc in docs)
            texts = ["\n".join([*doc.section_path, doc.content]) for doc in docs]
            rows.append(
                {
                    "id": case["id"],
                    "ms": round(1000 * (perf_counter() - start)),
                    **measure(texts, case["evidence"]),
                }
            )
    finally:
        close_rag()
        await close_database()
    save(RESULTS / "project.json", rows)
    print("原配置 Top 3 命中", sum(bool(r["rank"]) for r in rows), "/", len(rows))
