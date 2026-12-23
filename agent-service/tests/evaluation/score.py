"""以 PDF 页为依据核验多条件问题，保存每个方法的逐题命中位置。"""

import csv
from hashlib import file_digest
from statistics import mean

import numpy as np

from .corpus import ANSWER, CACHE, RESULTS, cases, digest, documents, normalize, read, save, splits


def fingerprint(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def shingles(text, n=16):
    s = normalize(text)
    return {s[i : i + n] for i in range(len(s) - n + 1)}


def original_phrase(page, phrase):
    """从原页恢复匹配片段的标点和百分号，保留评分用的标准化短语。"""
    page = "".join(page.split())
    offsets = [i for i, char in enumerate(page) for _ in normalize(char)]
    index = normalize(page).index(phrase)
    end = offsets[index + len(phrase) - 1] + 1
    if page[end : end + 1] in {"%", "％"}:
        end += 1
    return page[offsets[index] : end]


def audit():
    pdf, mu = read(CACHE / "pdf.json"), read(CACHE / "mupdf.json")
    source = {pid: name for pid, name, *_ in read(CACHE / "pg.json")}
    docs = documents()
    manifest, passages = {}, {}
    for pid, text in docs.items():
        name = source[pid]
        doc = pdf[name]
        variants = {"plain": doc["plain"], "layout": doc["layout"], "mupdf": mu[name], "indexed": [text]}
        passages[pid] = {key: [normalize(p) for p in pages] for key, pages in variants.items()}
        original = shingles("".join(doc["plain"]))
        indexed = shingles(text)
        common = len(original & indexed)
        manifest[pid] = {
            "file": name,
            "pages": len(doc["plain"]),
            "pdf_sha256": doc["sha256"],
            "indexed_sha256": digest(text),
            "coverage": round(common / len(original), 4),
            "traceable": round(common / len(indexed), 4),
        }
    results = []
    for row in cases():
        expected = row["evidence"]
        pid = row["product_id"]
        methods = passages[pid]
        page_ids = [
            [i for i, page in enumerate(methods["plain"], 1) if phrase in page] for phrase in expected
        ]
        assert all(page_ids), (row["id"], "找不到对应 PDF 原页")
        match = {key: all(any(a in p for p in pages) for a in expected) for key, pages in methods.items()}
        original = [
            original_phrase(pdf[source[pid]]["plain"][ids[0] - 1], phrase)
            for ids, phrase in zip(page_ids, expected, strict=True)
        ]
        results.append({**row, **match, "pages": page_ids, "original": original})
    save(RESULTS / "evidence.json", results)
    save(RESULTS / "sources.json", manifest)
    return results


def ranks(texts, expected):
    """找出每个必要证据首次出现的位置。空缺记为 0，不能跨片段拼凑短语。"""
    normalized = [normalize(t) for t in texts]
    return [next((i for i, t in enumerate(normalized, 1) if phrase in t), 0) for phrase in expected]


def measure(top, expected):
    positions = ranks(top, expected)
    complete = max(positions) if all(positions) else 0
    # 保留块内换行，仅截断最后一个可放入预算的结果。
    remaining = 1500
    budget = []
    for text in top:
        budget.append(text[:remaining])
        remaining -= len(budget[-1])
    return {
        "rank": complete,
        "hits": sum(bool(r) for r in positions),
        "hit1500": int(all(ranks(budget, expected))),
        "chars": sum(map(len, top)),
        "count": len(top),
    }


def score():
    questions = audit()
    pg, children = read(CACHE / "pg.json"), read(CACHE / "children.json")
    by_pk = {c["pk"]: c for c in children}
    parents = {uid: "\n".join([*titles, text]) for _, _, titles, text, uid in pg}
    milvus = read(CACHE / "ranks.json")
    corpus = splits()
    with np.load(CACHE / "vectors.npz") as cache:
        vectors = dict(cache)
    all_vectors = np.array([vectors[digest(c["text"])] for c in children])
    ablation = []
    rows = []
    for case in questions:
        qid, pid = case["id"], case["product_id"]
        q = vectors[digest(case["query"])]
        global_ids = np.argsort(np.linalg.norm(all_vectors - q, axis=1), kind="stable")[:3]
        raw = [children[i] for i in global_ids]
        correct = [parents[c["parent_id"]] for c in raw if c["product_id"] == pid]
        ablation.append(
            {
                "id": qid,
                "expected": pid,
                "returned": [c["product_id"] for c in raw],
                "hit": bool(measure(correct, case["evidence"])["rank"]),
            }
        )
        top = {}
        for name, groups in corpus.items():
            texts = groups[pid]
            matrix = np.array([vectors[digest(t)] for t in texts])
            nearest = np.argsort(np.linalg.norm(matrix - q, axis=1), kind="stable")[:3]
            top[name] = [texts[i] for i in nearest]
            if name == "child":
                blocks = [c for c in children if c["product_id"] == pid]
                ablation[-1]["filtered"] = [blocks[i]["product_id"] for i in nearest]
                top["parent"] = [parents[u] for u in dict.fromkeys(blocks[i]["parent_id"] for i in nearest)]
        for name in ["sparse", "dense", "rrf", "bge"]:
            matches = [by_pk[pk] for pk in milvus[qid][name][:3]]
            assert all(c["product_id"] == pid for c in matches)
            top[name + "_child"] = [c["text"] for c in matches]
            top[name + "_parent"] = [parents[u] for u in dict.fromkeys(c["parent_id"] for c in matches)]
        # 固定三个位置，不依据命中标签选择是否补查。
        top["dual"] = top["rrf_parent"][:2] + top["plain"][:1]
        for method, texts in top.items():
            rows.append(
                {
                    "id": qid,
                    "method": method,
                    **measure(texts, case["evidence"]),
                    "blocks": " ".join(digest(t)[:12] for t in texts),
                }
            )
    save(RESULTS / "filter.json", ablation)
    with (RESULTS / "scores.csv").open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    save(
        RESULTS / "run.json",
        {
            "cases_sha256": fingerprint(ANSWER / "cases.csv"),
            "routes_sha256": fingerprint(ANSWER / "routes.csv"),
            "parents": len(pg),
            "children": len(children),
            "blocks": {k: sum(map(len, v.values())) for k, v in corpus.items()},
            "reranker_sha256": fingerprint(CACHE / "model_quantized.onnx"),
            "tokenizer_sha256": fingerprint(CACHE / "tokenizer.json"),
            "bge_ms": {qid: data["bge_ms"] for qid, data in milvus.items()},
        },
    )
    for key in top:
        group = [r for r in rows if r["method"] == key]
        print(
            key,
            sum(r["rank"] == 1 for r in group),
            sum(r["rank"] > 0 for r in group),
            sum(r["hit1500"] for r in group),
            round(mean(r["chars"] for r in group)),
        )
