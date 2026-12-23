"""只依赖标准库，用已保存的逐题结果重算指标与 SVG。"""

import csv
from collections import Counter
from html import escape
from statistics import mean

from .corpus import ANSWER, RESULTS, read, save

LABELS = {
    "fixed": "固定窗口",
    "recursive": "递归切分",
    "section": "直接检索章节",
    "child": "带标题子块",
    "parent": "子块检索 → 父块返回",
    "sparse_child": "BM25 · 子块",
    "sparse_parent": "BM25 · 父块",
    "dense_child": "向量 · 子块",
    "dense_parent": "向量 · 父块",
    "rrf_child": "混合 RRF · 子块",
    "rrf_parent": "混合 RRF · 父块",
    "bge_child": "RRF + BGE · 子块",
    "bge_parent": "RRF + BGE · 父块",
    "plain": "PyPDF 原文",
    "pdf": "PyMuPDF 原文",
    "dual": "两条父块 + 一条原文",
}
INTENTS = {
    "chitchat": "闲聊",
    "recommendation_plan": "咨询",
    "claim": "理赔",
    "human_handoff": "人工",
    "fallback": "兜底",
}
INK, MUTED, BLUE, GREEN, TRACK = "#132e48", "#486078", "#245a96", "#04776c", "#e7eef3"


def scores():
    with (RESULTS / "scores.csv").open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def summarize(rows, questions):
    present = {q["id"] for q in questions if q["indexed"]}
    table = {}
    for name in LABELS:
        group = [r for r in rows if r["method"] == name]
        assert len(group) == len(questions) == len({r["id"] for r in group})
        ranks = [int(r["rank"]) for r in group]
        table[name] = {
            "n": len(group),
            "top1": ranks.count(1),
            "top3": sum(bool(i) for i in ranks),
            "covered": sum(int(r["rank"]) > 0 for r in group if r["id"] in present),
            "mrr": round(mean(1 / rank if rank else 0 for rank in ranks), 4),
            "budget": sum(int(r["hit1500"]) for r in group),
            "chars": round(mean(int(r["chars"]) for r in group)),
        }
    return table


class Chart:
    def __init__(self, title, note, height):
        self.lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{height}" viewBox="0 0 960 {height}">',
            f"<title>{escape(title)}</title>",
            '<style>text{font-family:Arial,"Microsoft YaHei","PingFang SC","Noto Sans CJK SC",sans-serif}</style>',
        ]
        self.rect(0, 0, 960, height, "#f7fafd", 16)
        self.text(32, 43, title, 25, INK, 700)
        self.text(32, 73, note, 15, MUTED)

    def rect(self, x, y, w, h, color, radius=0):
        self.lines.append(
            f'<rect x="{x}" y="{y}" width="{w:.2f}" height="{h}" rx="{radius}" fill="{color}"/>'
        )

    def text(self, x, y, value, size=16, color=INK, weight=400, anchor="start"):
        self.lines.append(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" '
            f'text-anchor="{anchor}">{escape(str(value))}</text>'
        )

    def write(self, name):
        path = ANSWER / "figures" / f"{name}.svg"
        path.parent.mkdir(exist_ok=True)
        path.write_text("\n".join([*self.lines, "</svg>"]), encoding="utf8")


def comparison(data, methods, title, note, filename):
    chart = Chart(title, note, 152 + 48 * len(methods))
    for x, label, color in [
        (238, "首条集齐", BLUE),
        (354, "第 2–3 条补齐", "#7fd1bd"),
        (516, "未集齐", TRACK),
    ]:
        chart.rect(x, 98, 16, 12, color, 2)
        chart.text(x + 22, 110, label, 14)
    chart.text(735, 110, "Top 3 命中", 14)
    chart.text(917, 110, "平均字数", 14, anchor="end")
    for i, key in enumerate(methods):
        row = data[key]
        y = 132 + i * 48
        chart.text(32, y + 18, LABELS[key], 17, INK, 600)
        width = 470 / row["n"]
        chart.rect(238, y, 470, 24, TRACK)
        chart.rect(238, y, width * row["top3"], 24, "#7fd1bd")
        chart.rect(238, y, width * row["top1"], 24, BLUE)
        chart.text(246, y + 18, row["top1"], 15, "white", 700)
        chart.text(735, y + 18, f"{row['top3']}/{row['n']}", 18, GREEN, 700)
        chart.text(917, y + 18, row["chars"], 17, MUTED, anchor="end")
    chart.write(filename)


def parsing(ev):
    chart = Chart(
        "从原页到索引，关键条款还在吗？",
        "左侧按题检查完整证据，右侧按产品计算原文连续 16 字片段的覆盖率。",
        464,
    )
    for i, (key, name) in enumerate(
        [
            ("plain", "PyPDF · 普通"),
            ("layout", "PyPDF · 布局"),
            ("mupdf", "PyMuPDF"),
            ("indexed", "已入库的章节"),
        ]
    ):
        y = 124 + 78 * i
        count = sum(r[key] for r in ev)
        chart.text(32, y, name, 17, INK, 600)
        chart.text(396, y, f"{count} / {len(ev)}", 18, GREEN, 700, "end")
        chart.rect(32, y + 14, 364, 14, TRACK, 5)
        chart.rect(32, y + 14, 364 * count / len(ev), 14, GREEN, 5)
    chart.text(32, 432, "标注依照 PyPDF 普通模式逐页核验。", 14, MUTED)
    for i, (pid, doc) in enumerate(
        sorted(read(RESULTS / "sources.json").items(), key=lambda item: int(item[0]))
    ):
        y = 103 + 28 * i
        chart.text(462, y + 13, f"产品 {int(pid):02}  ·  {doc['pages']} 页", 14)
        chart.rect(590, y, 246, 14, TRACK, 3)
        chart.rect(590, y, 246 * doc["coverage"], 14, BLUE if doc["pages"] <= 20 else "#b85a26", 3)
        chart.text(912, y + 12, f"{doc['coverage']:.1%}", 15, INK, 600, "end")
    chart.write("parsing")


def agent():
    routes, runs = read(RESULTS / "routes.json"), read(RESULTS / "agent.json")
    c = Counter((r["intent"], r["actual"]) for r in routes)
    chart = Chart(
        "智能体实测  /  意图分流与条款引用",
        "本机 Qwen3.5 0.8B  ·  左侧为独立路由题，右侧为给出产品 ID 的 LangGraph 问答。",
        476,
    )
    chart.text(32, 117, "预期 ↓   预测 →", 14, MUTED)
    for i, (label, name) in enumerate(INTENTS.items()):
        chart.text(161 + 62 * i, 117, name, 15, INK, 600, "middle")
        chart.text(32, 166 + 57 * i, name, 16)
        for j, predicted in enumerate(INTENTS):
            n = c[label, predicted]
            fill = TRACK if not n else GREEN if i == j else "#f7ca96"
            chart.rect(132 + 62 * j, 134 + 57 * i, 57, 49, fill, 6)
            chart.text(161 + 62 * j, 166 + 57 * i, n, 18, "white" if i == j and n else INK, 600, "middle")
    total = sum(c[i, i] for i in INTENTS)
    chart.text(
        32,
        446,
        f"路由命中 {total}/{len(routes)}   ·   异常 {sum(r['actual'] == 'error' for r in routes)}",
        16,
        INK,
        600,
    )
    for i, (name, n) in enumerate(
        [
            ("执行条款工具", sum("retrieve_insurance_clause" in r["calls"] for r in runs)),
            ("引用可回查且产品正确", sum(r["refs_valid"] for r in runs)),
            ("引文包含全部标注短语", sum(r["supported"] for r in runs)),
            ("同时命中答案关键词", sum(r["supported"] and r["fact"] for r in runs)),
        ]
    ):
        y = 155 + i * 76
        chart.text(514, y, name, 16, INK, 600)
        chart.text(918, y, f"{n}/{len(runs)}", 18, BLUE, 700, "end")
        chart.rect(514, y + 14, 404, 16, TRACK, 4)
        chart.rect(514, y + 14, 404 * n / len(runs), 16, BLUE, 4)
    chart.write("agent")


def product_filter(data):
    records = read(RESULTS / "filter.json")
    n = len(records)
    chart = Chart(
        "确定产品后，限制检索范围能减少多少误引？",
        "对同一批向量做精确 L2 排序。左列为全库搜索，右列先按已知产品 ID 筛选。",
        336,
    )
    for i, (name, before, after) in enumerate(
        [
            (
                "第一条产品正确",
                sum(r["returned"][0] == r["expected"] for r in records),
                sum(r["filtered"][0] == r["expected"] for r in records),
            ),
            (
                "前三条全属目标产品",
                sum(set(r["returned"]) == {r["expected"]} for r in records),
                sum(set(r["filtered"]) == {r["expected"]} for r in records),
            ),
            ("目标产品的证据完整", sum(r["hit"] for r in records), data["parent"]["top3"]),
        ]
    ):
        y = 148 + 64 * i
        chart.text(32, y + 17, name, 17, INK, 600)
        for x, v, color, label in [(254, before, BLUE, "全库"), (604, after, GREEN, "限定产品 ID")]:
            if i == 0:
                chart.text(x, 119, label, 16, color, 700)
            chart.rect(x, y, 236, 20, TRACK)
            chart.rect(x, y, 236 * v / n, 20, color)
            chart.text(x + 254, y + 17, f"{v}/{n}", 17, color, 700)
    chart.write("filter")


def render():
    ev = read(RESULTS / "evidence.json")
    data = summarize(scores(), ev)
    save(RESULTS / "summary.json", data)
    parsing(ev)
    product_filter(data)
    comparison(
        data,
        ["fixed", "recursive", "section", "child", "parent"],
        "保持语料和向量模型一致，只改变切分与返回方式",
        "相同产品内按 L2 距离精确排序  ·  固定窗与递归均为 500 字、重叠 50 字  ·  结果最多 3 条",
        "splits",
    )
    comparison(
        data,
        ["sparse_parent", "dense_parent", "rrf_parent", "bge_child", "bge_parent"],
        "对比召回、融合与本地重排",
        "真实 Milvus 子块索引  ·  双路各取 10 条  ·  BGE 在 RRF 前 10 条上重排  ·  均限制产品 ID",
        "retrieval",
    )
    comparison(
        data,
        ["pdf", "plain", "rrf_parent", "dual"],
        "增加原文检索，能补回遗漏的条款吗？",
        "探索性对照  ·  原文采用递归切分与向量检索  ·  组合固定取两条 RRF 父块和一条 PyPDF 原文",
        "dual",
    )
    agent()
