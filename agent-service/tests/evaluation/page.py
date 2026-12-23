"""把统一报告、对比图和本地/云端逐题明细打包到 answer/REPORT.html。"""

import json
import re
from base64 import b64encode

from markdown_it import MarkdownIt

from .charts import LABELS, scores
from .corpus import ANSWER, RESULTS, ROOT, read


def build():
    body = MarkdownIt().enable("table").render((ANSWER / "REPORT.md").read_text(encoding="utf8"))
    for path in (ANSWER / "figures").glob("*.svg"):
        image = b64encode(path.read_bytes()).decode("ascii")
        body = body.replace(f'src="figures/{path.name}"', f'src="data:image/svg+xml;base64,{image}"')
    body = re.sub(r"<table>.*?</table>", r'<div class="scroll">\g<0></div>', body, flags=re.DOTALL)
    questions = {q["id"]: q for q in read(RESULTS / "evidence.json")}
    sources = read(RESULTS / "sources.json")
    for question in questions.values():
        question["file"] = sources[str(question["product_id"])]["file"]
        question["ranks"] = {}
    for row in scores():
        questions[row["id"]]["ranks"][LABELS[row["method"]]] = int(row["rank"])
    for row in read(RESULTS / "agent.json"):
        questions[row["id"]]["agent"] = row
    if (RESULTS / "project.json").exists():
        for row in read(RESULTS / "project.json"):
            questions[row["id"]]["ranks"]["云端重排 · 父块"] = int(row["rank"])
    if (RESULTS / "agent_project.json").exists():
        for row in read(RESULTS / "agent_project.json"):
            questions[row["id"]]["cloud_agent"] = row
    data = json.dumps(questions, ensure_ascii=False).replace("<", r"\u003c")
    panel = (ROOT / "templates" / "explorer.html.j2").read_text(encoding="utf8").replace("/*DATA*/", data)
    body = body.replace("<h2>1　", panel + "<h2>1　")
    (ANSWER / "REPORT.html").write_text(HEADER + body + "</main></body></html>", encoding="utf8")


HEADER = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>保险顾问 · 本地与云端分层测评</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f1f5f8;color:#19344a;
font:16px/1.85 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:1110px;margin:auto;padding:45px clamp(18px,5vw,72px);background:white}
h1,h2,h3{line-height:1.4;color:#112f4a}h1{font-size:clamp(27px,4vw,37px)}
h2{margin-top:2em;border-top:1px solid #dce5ea;padding-top:1.25em}
a,strong{color:#06685f}a{text-underline-offset:4px}code{background:#eff4fa;overflow-wrap:anywhere}
table{border-collapse:collapse;width:100%;font-size:15px}th{background:#e8f1f6;white-space:nowrap}
td,th{padding:10px;text-align:left;border-bottom:1px solid #dce6ea;vertical-align:top}
tr:nth-child(even){background:#f7fafb}img{display:block;width:100%;height:auto}
.scroll{overflow:auto}section{margin-top:38px;background:#eef6f6;border-radius:16px;padding:24px}
select{display:block;width:100%;padding:11px;font:inherit;border:1px solid #8eb4bb;border-radius:8px}
#grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:8px;margin:16px 0}
#grid div{background:white;padding:10px;border-radius:6px;font-size:14px}
#grid b{display:block;color:#057164}#grid .miss{color:#ac4918}pre{white-space:pre-wrap;font:inherit}
@media print{section{display:none}img,tr{break-inside:avoid}main{padding:0}body{font-size:12px}}
</style><body><main>"""


if __name__ == "__main__":
    build()
