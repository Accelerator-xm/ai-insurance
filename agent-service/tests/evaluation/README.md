# 智能体与条款检索测评

[统一报告](answer/REPORT.md) · [离线浏览器版](answer/REPORT.html) · [Notebook](answer/evaluation.ipynb) · [检索题库](answer/cases.csv) · [路由题库](answer/routes.csv)

报告按解析、入库、切分、检索、路由、问答和故障恢复组织，本地与云端配置在对应章节直接对比。输出统一保存在 `answer/`，只有一份 `REPORT.md` 及其浏览器版；报告正文需要人工复核，不会因重跑自动改写结论。

```text
tests/evaluation/
├── README.md                 # 运行和维护说明
├── *.py                      # 测评、评分、绘图和网页生成代码
├── requirements*.txt         # 评测与绘图依赖
├── templates/                # 网页组件源模板
├── .cache/                   # 原始快照、向量、模型与备份，Git 忽略
└── answer/
    ├── REPORT.md             # 本地与云端合并报告
    ├── REPORT.html           # 内嵌图表和逐题查看组件的离线网页
    ├── evaluation.ipynb      # 只读复核 Notebook
    ├── cases.csv             # 60 道检索题及标注短语
    ├── routes.csv            # 30 道意图分类题
    ├── figures/              # SVG / PNG 图表
    └── results/              # 本地与云端的逐题结果和运行配置
```

以下命令均从项目的 `agent-service` 目录执行。

## 离线查看与复核

打开 `answer/REPORT.html` 可直接查看全部图表和本地/云端逐题回答。Notebook 支持按产品、题型和题号筛选，只读随附结果，不请求模型或写数据库。

```bash
uv sync
uv run python -m unittest discover -s tests -v
uv run python -m tests.evaluation charts
uv run python -m tests.evaluation.cloud_charts
```

`charts` 重算本地指标并生成解析、切分、检索等图；`cloud_charts` 生成六组本地/云端对比图，并调用 `page` 重建统一网页。也可单独执行：

```bash
uv run python -m tests.evaluation.page
```

绘图依赖安装在独立缓存目录，不修改服务环境。脚本会查找本机中文字体，也可用 `EVAL_CJK_FONT` 指定字体文件：

```bash
uv pip install --target tests/evaluation/.cache/plotlib -r tests/evaluation/requirements-plots.txt
EVAL_CJK_FONT=/path/to/NotoSansCJKsc-Regular.otf .venv/bin/python -m tests.evaluation.cloud_charts
```

耗时图 `answer/figures/cloud_latency.svg` 使用分段对数纵轴：路由 0–2 秒、问答 0–10 秒内保持线性，更高区间压缩展示，包含全部样本。该变换在图内明确标注，零耗时规则样本也保留。

## 结果文件

| 文件（均位于 answer/results/） | 内容 |
|---|---|
| `scores.csv`、`summary.json` | 本地 60 题 × 16 种检索/切分方案的逐题记录和汇总 |
| `project.json` | 项目云端重排的 60 题检索结果 |
| `routes.json`、`routes_project.json` | 本地与云端路由结果 |
| `agent.json`、`agent_project.json` | 本地与云端问答原文、工具调用、引用与关键词检查 |
| `cloud_summary.json` | 本地/云端对比汇总，绘图前校验与逐题数据一致 |
| `evidence.json`、`sources.json` | 原始证据片段、PDF 页码及文件哈希 |
| `filter.json`、`integrity.json` | 产品过滤对照及内存故障注入结果 |
| `run.json`、`cloud_run.json`、`environment.json` | 配置、版本与复核记录 |
| `cloud_corpus_check.json` | 知识库与对照快照的一致性检查 |

`scores.csv` 每行一个题目与方法组合。`rank=0` 表示前三条没有集齐证据，1–3 表示首次集齐的位置；`hits` 是匹配短语数，`hit1500` 是截断至 1500 字后的完整命中标志，`blocks` 保存返回文本的哈希摘要。完整短语命中和答案关键词检查都不等于整段语义正确。

## 重跑测评

按[项目说明](../../../README.md)配置 `.env` 和 Docker。须已有内容一致的 PostgreSQL 父块及 Milvus `insurance_collection`；空库不会自动产生条款数据。重跑前核对 `answer/results/sources.json`，暂停重建索引。

项目向量模型是 Ollama `qwen3-embedding:0.6b`；本地对话对照是 `qwen3.5:0.8b`，本地重排使用 ONNX BGE。额外依赖和模型存放在忽略的 `.cache/`，不改变服务依赖文件：

```bash
export PYTHONPATH="$PWD/tests/evaluation/.cache/lib:$PWD"
cache=tests/evaluation/.cache
mkdir -p "$cache"
uv pip install --target "$cache/lib" --no-deps -r tests/evaluation/requirements.txt
curl -fL https://huggingface.co/Xenova/bge-reranker-base/resolve/main/tokenizer.json -o "$cache/tokenizer.json"
curl -fL https://huggingface.co/Xenova/bge-reranker-base/resolve/main/onnx/model_quantized.onnx -o "$cache/model_quantized.onnx"
```

对照 `answer/results/run.json` 的摘要。向量缓存按文本哈希去重；更换嵌入权重时须移走旧向量缓存。更换语料时，先更新产品 ID、题集和标注再重跑：

```bash
.venv/bin/python -m tests.evaluation snapshot
.venv/bin/python -m tests.evaluation retrieve
.venv/bin/python -m tests.evaluation score
.venv/bin/python -m tests.evaluation agent
.venv/bin/python -m tests.evaluation integrity
.venv/bin/python -m tests.evaluation charts
```

| 阶段 | 行为 |
|---|---|
| `snapshot` | 只读导出父子块，解析本地 PDF 的 PyPDF 普通、布局和 PyMuPDF 文本 |
| `retrieve` | 真实集合上运行向量、BM25、RRF 和本地重排，并缓存向量 |
| `score` | 核对原页证据，比较切分、产品过滤、父子块、原文补查和预算 |
| `agent` | 使用本地模型运行路由和问答，独立内存会话，不批准方案写入 |
| `integrity` | 用内存替身注入父块事务失败、缺失与跨产品错配 |
| `project` | 执行真实项目检索器和云端重排，失败即停 |
| `project-agent` | 使用项目云端对话模型执行路由与问答 |

云端阶段会向配置的模型服务发送测评题及候选条款，可能产生费用。确认数据发送范围后运行；以下命令在子进程中移除代理变量以直连，不更改全局代理：

```bash
env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY -u http_proxy -u https_proxy -u all_proxy .venv/bin/python -m tests.evaluation project
env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY -u http_proxy -u https_proxy -u all_proxy .venv/bin/python -m tests.evaluation project-agent
```

云端结果使用 `project` 文件名，不覆盖本地对照。知识库查询向量仍使用原嵌入模型，以保持索引空间一致。更新逐题数据后需同步复核 `cloud_summary.json` 和报告正文，再重建图表；数值不一致时绘图会停止。脚本按小规模集合设计，单次导出上限 16384 条并检查行数。
