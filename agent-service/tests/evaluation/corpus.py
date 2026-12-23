"""从项目数据库和原始 PDF 生成本地只读评测快照。"""

import json
import logging
import re
import unicodedata
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".cache"
ANSWER = ROOT / "answer"
RESULTS = ANSWER / "results"
PDF = ROOT.parents[1] / "data/raw/kb"
COLLECTION = "insurance_collection"


def normalize(text):
    text = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", text)


def digest(text):
    return sha256(text.encode()).hexdigest()


def save(path, data):
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def parse_pdf():
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    documents = {}
    for path in sorted(PDF.glob("*.pdf")):
        reader = PdfReader(path)
        documents[path.name] = {
            "sha256": sha256(path.read_bytes()).hexdigest(),
            **{
                mode: [page.extract_text(extraction_mode=mode) for page in reader.pages]
                for mode in ["plain", "layout"]
            },
        }
        print(path.name, len(reader.pages))
    save(CACHE / "pdf.json", documents)


def snapshot():
    import psycopg
    from pymilvus import MilvusClient

    from app.core.config import settings

    with psycopg.connect(settings.db.checkpoint_url) as db:
        parents = db.execute(
            "SELECT product_id, clause_name, section_path, content, id::text FROM parent_chunks ORDER BY id"
        ).fetchall()
    client = MilvusClient(uri=settings.rag.milvus_url)
    children = client.query(
        COLLECTION,
        filter="product_id > 0",
        output_fields=["pk", "product_id", "parent_id", "text"],
        limit=16384,
        consistency_level="Strong",
    )
    assert len(children) == client.query(COLLECTION, filter="", output_fields=["count(*)"])[0]["count(*)"]
    print(client.describe_index(COLLECTION, "dense"))
    client.close()
    save(CACHE / "pg.json", parents)
    save(CACHE / "children.json", sorted(children, key=lambda child: child["pk"]))


def documents():
    """同一产品按入库顺序重组，保留标题。旧表没有记录原始页码。"""
    parents = {uuid: (pid, name, titles, text) for pid, name, titles, text, uuid in read(CACHE / "pg.json")}
    children = read(CACHE / "children.json")
    order = dict.fromkeys(c["parent_id"] for c in children)
    assert parents.keys() == order.keys(), "父子 ID 集合不一致，请先核查索引"
    sections = {}
    for uuid in order:
        pid, _, titles, text = parents[uuid]
        sections.setdefault(pid, []).append("\n".join([*titles, text]))
    assert all(parents[c["parent_id"]][0] == c["product_id"] for c in children)
    return {pid: "\n\n".join(parts) for pid, parts in sections.items()}


def splits():
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    recursive = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50,
        separators=["\n\n", "\n", "。", "；", ";", "，", ","],
        keep_separator="end",
    )
    blocks = {"fixed": {}, "recursive": {}, "section": {}, "child": {}}
    for pid, text in documents().items():
        blocks["fixed"][pid] = [text[i : i + 500] for i in range(0, len(text), 450)]
        blocks["recursive"][pid] = recursive.split_text(text)
    for pid, _, titles, text, _ in read(CACHE / "pg.json"):
        blocks["section"].setdefault(pid, []).append("\n".join([*titles, text]))
    for row in read(CACHE / "children.json"):
        blocks["child"].setdefault(row["product_id"], []).append(row["text"])
    blocks["pdf"] = {}
    blocks["plain"] = {}
    source = read(CACHE / "pdf.json")
    raw = read(CACHE / "mupdf.json")
    for pid, name in {r[0]: r[1] for r in read(CACHE / "pg.json")}.items():
        blocks["plain"][pid] = recursive.split_text("\n\n".join(source[name]["plain"]))
        blocks["pdf"][pid] = recursive.split_text("\n\n".join(raw[name]))
    return blocks


def embeddings(texts):
    import numpy as np
    from langchain_ollama import OllamaEmbeddings

    model = OllamaEmbeddings(model="qwen3-embedding:0.6b", dimensions=1024)
    file = CACHE / "vectors.npz"
    vectors = {}
    if file.exists():
        with np.load(file) as cache:
            vectors = dict(cache)
    missing = {digest(t): t for t in texts if digest(t) not in vectors}
    keys = list(missing)
    print("待向量化", len(keys))
    for start in range(0, len(keys), 16):
        batch = keys[start : start + 16]
        result = model.embed_documents([missing[k] for k in batch])
        vectors.update(zip(batch, np.array(result, dtype=np.float32), strict=True))
        if (start // 16) % 10 == 0 or start + 16 >= len(keys):
            np.savez(file, **vectors)
            print("已完成", start + len(batch))
    return vectors


def cases():
    import csv

    with (ANSWER / "cases.csv").open(encoding="utf8") as file:
        return [
            {**row, "product_id": int(row["product_id"]), "evidence": row["evidence"].split("|")}
            for row in csv.DictReader(file)
        ]


def mupdf():
    import pymupdf

    docs = {}
    for path in sorted(PDF.glob("*.pdf")):
        with pymupdf.open(path) as pdf:
            docs[path.name] = [page.get_text(sort=True) for page in pdf]
    save(CACHE / "mupdf.json", docs)
