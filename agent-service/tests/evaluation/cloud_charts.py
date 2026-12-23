"""从已保存结果生成云端/本地对比图和可离线浏览的云端报告，不调用模型。"""

import csv
import importlib.util
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if importlib.util.find_spec("matplotlib") is None:
    sys.path.insert(0, str(ROOT / ".cache" / "plotlib"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import PercentFormatter
from matplotlib.ticker import FuncFormatter

ANSWER = ROOT / "answer"
RESULTS, FIGURES = ANSWER / "results", ANSWER / "figures"
LOCAL, CLOUD, BGE = "#3F6EAC", "#008878", "#B67B24"
INK, MUTED, GRID, BG = "#17334A", "#536778", "#DFE6EC", "#F6F8FB"
NAMES = ["cloud_overview", "cloud_retrieval", "cloud_routes", "cloud_answers", "cloud_cases", "cloud_latency"]


def read(name):
    return json.loads((RESULTS / name).read_text(encoding="utf8"))


def configure():
    candidates = [
        Path(os.environ.get("EVAL_CJK_FONT", "/nonexistent")),
        ROOT / ".cache" / "NotoSansCJKsc-Regular.otf",
        Path.home() / ".cache/deeplearning-assets/NotoSansCJKsc-Regular.otf",
    ]
    for font in candidates:
        if font.is_file():
            font_manager.fontManager.addfont(str(font))
            plt.rcParams["font.family"] = font_manager.FontProperties(fname=font).get_name()
            break
    else:
        installed = {font.name for font in font_manager.fontManager.ttflist}
        for name in ["Noto Sans CJK SC", "Microsoft YaHei", "SimHei", "PingFang SC"]:
            if name in installed:
                plt.rcParams["font.family"] = name
                break
        else:
            raise RuntimeError("请通过 EVAL_CJK_FONT 指定一个中文字体文件。")
    plt.rcParams.update({
        "font.size": 11, "text.color": INK, "axes.labelcolor": MUTED,
        "axes.titlecolor": INK, "xtick.color": MUTED, "ytick.color": INK,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.spines.left": False, "axes.spines.bottom": False,
        "axes.axisbelow": True, "axes.unicode_minus": False,
        "figure.facecolor": BG, "axes.facecolor": BG, "savefig.facecolor": BG,
        "svg.fonttype": "path", "svg.hashsalt": "insurance-cloud-evaluation",
    })


def canvas(title, subtitle, note, size=(13, 5.4)):
    fig = plt.figure(figsize=size)
    fig.text(.035, .95, title, fontsize=21, weight="bold", va="top")
    fig.text(.035, .855, subtitle, fontsize=10.5, color=MUTED, va="top")
    fig.text(.035, .035, note, fontsize=9.5, color=MUTED, va="bottom")
    return fig


def save(fig, name):
    FIGURES.mkdir(exist_ok=True)
    for ext in ["svg", "png"]:
        metadata = {"Date": None} if ext == "svg" else None
        fig.savefig(FIGURES / f"{name}.{ext}", dpi=170, metadata=metadata)
    plt.close(fig)


def joint(row):
    return row["supported"] and row["fact"]


def overview(summary, baseline):
    fig = canvas(
        "本地与云端：检索、路由与问答检查的对比",
        "相同题集与条款快照；每个面板标明自己的分母。百分比坐标均从 0 开始。",
        "问答通过 = 引用有效 + 引文证据短语齐全 + 答案关键词命中；不等于整段语义完全正确。",
    )
    axes = fig.subplots(1, 3)
    fig.subplots_adjust(left=.055, right=.98, top=.73, bottom=.21, wspace=.32)
    groups = [
        ("检索：前三条证据完整", 60, [baseline["rrf_parent"]["top3"], baseline["bge_parent"]["top3"], summary["cloud_retrieval"]["top3"]], ["本地 RRF", "本地 BGE", "云端重排"], [LOCAL, BGE, CLOUD]),
        ("路由：分类命中", 30, [summary["local_routes"]["correct"], summary["cloud_routes"]["correct"]], ["本地模型", "云端模型"], [LOCAL, CLOUD]),
        ("问答：三项检查同时通过", 12, [summary["local_answers"]["joint"], summary["cloud_answers"]["joint"]], ["本地配置", "云端配置"], [LOCAL, CLOUD]),
    ]
    for ax, (title, total, counts, labels, colors) in zip(axes, groups, strict=True):
        values = np.array(counts) / total * 100
        ax.bar(range(len(counts)), values, color=colors, width=.53)
        ax.set(ylim=(0, 122), xticks=range(len(labels)), xticklabels=labels, yticks=[0, 25, 50, 75, 100])
        ax.yaxis.set_major_formatter(PercentFormatter())
        ax.set_title(title, fontsize=13, loc="left", pad=17)
        ax.grid(axis="y", color=GRID)
        ax.tick_params(length=0)
        for i, (n, value) in enumerate(zip(counts, values, strict=True)):
            ax.text(i, value + 3, f"{n}/{total}\n{value:.1f}%", ha="center", fontsize=11, weight="bold")
    save(fig, "cloud_overview")


def retrieval(summary, baseline):
    fig = canvas(
        "云端重排把完整证据提前到第一条",
        "60 道检索题；相同 530 个父块、663 个子块。首条与第 2–3 条补齐互斥，合计为 Top 3。",
        "灰色不全是排序失败：云端未命中的 10 题，恰好都缺少完整的入库证据短语。",
    )
    ax = fig.add_axes([.18, .25, .73, .48])
    rows = [baseline["rrf_parent"], baseline["bge_parent"], summary["cloud_retrieval"]]
    first = np.array([x["top1"] for x in rows])
    extra = np.array([x["top3"] - x["top1"] for x in rows])
    missing = 60 - first - extra
    y = np.arange(3)
    for values, left, color, label in [
        (first, np.zeros(3), CLOUD, "首条证据齐全"),
        (extra, first, "#91CDBF", "第 2–3 条补齐"),
        (missing, first + extra, "#DEE4EB", "前三条未集齐"),
    ]:
        ax.barh(y, values, left=left, color=color, height=.5, label=label)
        for i, n in enumerate(values):
            if n >= 3:
                ax.text(left[i] + n / 2, i, str(n), ha="center", va="center", color="white" if label.startswith("首条") else INK, weight="bold")
    for i, x in enumerate(rows):
        ax.text(61.3, i, f"{x['top3']}/60", va="center", weight="bold")
    ax.axvline(50, color=MUTED, linestyle=(0, (4, 3)), linewidth=1)
    ax.text(50, -.53, "索引可覆盖 50 题", ha="right", color=MUTED, fontsize=10)
    ax.annotate("仅 1 题需后续结果补齐", xy=(49.5, 2), xytext=(35, 2.66), fontsize=10,
                arrowprops={"arrowstyle": "->", "color": MUTED}, color=MUTED)
    ax.set(yticks=y, yticklabels=["本地 RRF → 父块", "本地 BGE → 父块", "云端重排 → 父块"], xlim=(0, 66), ylim=(2.9, -.8), xticks=range(0, 61, 10), xlabel="题数")
    ax.tick_params(length=0)
    ax.legend(loc="lower left", bbox_to_anchor=(-.01, -.34), frameon=False, ncols=3, fontsize=10)
    save(fig, "cloud_retrieval")


def routes(local, cloud):
    keys = ["chitchat", "recommendation_plan", "claim", "human_handoff", "fallback"]
    labels = ["闲聊", "咨询/方案", "理赔/保单", "人工", "兜底"]
    fig = canvas("路由混淆矩阵：5 道本地误分在云端均命中", "行是预期分类，列是实际分类；两图共用 0–6 的颜色刻度。", "每类 6 题，共 30 题；其中 3 条寒暄由规则处理，其余 27 条由相应模型分类。", size=(13, 6.4))
    axes = fig.subplots(1, 2)
    fig.subplots_adjust(left=.09, right=.93, top=.72, bottom=.23, wspace=.38)
    cmap = LinearSegmentedColormap.from_list("hits", ["#F0F3F6", "#008878"])
    for ax, data, name in zip(axes, [local, cloud], ["本地 Qwen3.5 0.8B", "云端 DeepSeek"], strict=True):
        matrix = np.array([[sum(r["intent"] == k and r["actual"] == a for r in data) for a in keys] for k in keys])
        im = ax.imshow(matrix, cmap=cmap, vmin=0, vmax=6)
        for (i, j), n in np.ndenumerate(matrix):
            ax.text(j, i, str(n), ha="center", va="center", color="white" if n >= 4 else INK, fontsize=13, weight="bold")
        ax.set(xticks=range(5), xticklabels=[s.replace("/", "/\n") for s in labels], yticks=range(5), yticklabels=labels, xlabel="实际分类", ylabel="预期分类")
        ax.set_title(f"{name}  ·  {np.trace(matrix)}/30", fontsize=13, pad=12)
        ax.tick_params(length=0, labelsize=10)
    fig.colorbar(im, ax=axes, fraction=.025, pad=.04, ticks=range(7), label="题数")
    save(fig, "cloud_routes")


def answers(summary):
    fig = canvas("问答质量：调用工具之后，证据是否跟得上？", "每项分母均为 12；本地配置为 Qwen3.5 0.8B + RRF，云端为 DeepSeek + 云端重排。", "前三项是逐步收紧的证据检查；答案关键词为独立检查，不能把各行相加。", size=(13, 6))
    ax = fig.add_axes([.27, .22, .65, .52])
    keys = ["tool", "refs_valid", "supported", "fact", "joint"]
    labels = ["执行条款检索工具", "引用有效且产品匹配", "引用证据短语齐全", "答案关键词命中（独立）", "引用 + 证据 + 关键词"]
    y = np.arange(len(keys))
    for offset, data, color, name in [(-.17, summary["local_answers"], LOCAL, "本地配置"), (.17, summary["cloud_answers"], CLOUD, "云端配置")]:
        values = [data[k] for k in keys]
        ax.barh(y + offset, values, color=color, height=.28, label=name)
        for i, n in enumerate(values):
            ax.text(n + .16, y[i] + offset, f"{n}/12", va="center", fontsize=10, color=color, weight="bold")
    ax.set(yticks=y, yticklabels=labels, xlim=(0, 13.5), xticks=[0, 3, 6, 9, 12], xlabel="通过检查的题数")
    ax.invert_yaxis()
    ax.tick_params(length=0)
    ax.grid(axis="x", color=GRID)
    ax.legend(loc="lower left", bbox_to_anchor=(-.01, 1.03), ncols=2, frameon=False)
    save(fig, "cloud_answers")


def cases(local, cloud):
    questions = {r["id"]: r["query"] for r in csv.DictReader((ANSWER / "cases.csv").open(encoding="utf8"))}
    ids = [r["id"] for r in cloud]
    by_id = [{r["id"]: r for r in rows} for rows in [local, cloud]]
    matrix = np.array([[int(joint(rows[key])) for rows in by_id] for key in ids])
    fig = canvas("逐题对照：哪些问答通过了三项检查？", "单元格检查：引用可回查且产品匹配、引文证据短语齐全、答案关键词命中。", "这些 12 题均明确给出产品 ID，且原索引包含必要证据；不包含缺失证据或无答案题。", size=(13, 8.8))
    ax = fig.add_axes([.54, .17, .37, .63])
    ax.imshow(matrix, cmap=LinearSegmentedColormap.from_list("pass", ["#E4E9EF", CLOUD]), vmin=0, vmax=1, aspect="auto")
    for (i, j), n in np.ndenumerate(matrix):
        ax.text(j, i, "通过" if n else "未通过", ha="center", va="center", color="white" if n else MUTED, fontsize=11)
    labels = [f"{key}  {questions[key]}" for key in ids]
    # 把较长题干换成两行，保留完整问题。
    labels = [s.replace("？", "？\n", 1).rstrip() if len(s) > 31 else s for s in labels]
    ax.set(yticks=range(len(ids)), yticklabels=labels, xticks=[0, 1], xticklabels=["本地配置", "云端配置"])
    ax.tick_params(length=0, labelsize=10)
    ax.xaxis.tick_top()
    ax.set_yticks(np.arange(-.5, len(ids), 1), minor=True)
    ax.grid(which="minor", axis="y", color=BG, linewidth=4)
    save(fig, "cloud_cases")


def latency(local_routes, cloud_routes, local_answers, cloud_answers):
    fig = canvas("耗时分布：主体样本与长尾同时可见", "纵轴在路由 0–2 秒、问答 0–10 秒内保持线性；更高区间按对数压缩，保留全部样本。", "点为单题，箱体为第 25–75 百分位，横线为中位数；资源与生成配置不同，不能视为并发性能结论。", size=(13, 6.4))
    axes = fig.subplots(1, 2)
    fig.subplots_adjust(left=.07, right=.98, top=.73, bottom=.23, wspace=.28)
    rng = np.random.default_rng(42)
    for ax, data, title, threshold, ticks in zip(axes, [[local_routes, cloud_routes], [local_answers, cloud_answers]], ["路由全流程 · 各 30 题（含 3 条规则）", "智能体问答全流程 · 各 12 题"], [2, 10], [[0, .5, 1, 1.5, 2, 5, 10], [0, 2, 4, 6, 8, 10, 20, 40]], strict=True):
        series = [[r["ms"] / 1000 for r in rows] for rows in data]
        boxes = ax.boxplot(series, positions=[0, 1], widths=.35, patch_artist=True, showfliers=False, medianprops={"color": INK, "linewidth": 2})
        for i, (values, color) in enumerate(zip(series, [LOCAL, CLOUD], strict=True)):
            boxes["boxes"][i].set(facecolor=color, alpha=.18, edgecolor=color)
            ax.scatter(i + rng.uniform(-.105, .105, len(values)), values, color=color, s=22, alpha=.75, zorder=3)
            ax.text(i, threshold * .88, f"中位数 {np.median(values):.2f}s", ha="center", fontsize=11, color=color, weight="bold")
        ax.set_yscale("symlog", linthresh=threshold, linscale=1, base=10)
        ax.set(xticks=[0, 1], xticklabels=["本地配置", "云端配置"], ylabel="耗时（秒；分段对数轴）", ylim=(0, max(max(v) for v in series) * 1.2), yticks=ticks)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}"))
        ax.axhline(threshold, color=MUTED, linewidth=1, linestyle=(0, (4, 3)))
        ax.text(.97, threshold, f"{threshold} 秒以上压缩", transform=ax.get_yaxis_transform(), va="bottom", ha="right", fontsize=9, color=MUTED)
        ax.set_title(title, fontsize=12, loc="left", pad=15)
        ax.grid(axis="y", color=GRID)
        ax.tick_params(length=0)
    save(fig, "cloud_latency")


def build_page():
    from .page import build

    build()


def main():
    configure()
    summary, baseline = read("cloud_summary.json"), read("summary.json")
    local_routes, cloud_routes = read("routes.json"), read("routes_project.json")
    local_answers, cloud_answers = read("agent.json"), read("agent_project.json")
    retrieval_rows = read("project.json")
    assert len(retrieval_rows) == summary["cloud_retrieval"]["n"] == 60
    assert sum(r["rank"] == 1 for r in retrieval_rows) == summary["cloud_retrieval"]["top1"]
    assert sum(r["rank"] > 0 for r in retrieval_rows) == summary["cloud_retrieval"]["top3"]
    for name, routes_rows, answer_rows in [("local", local_routes, local_answers), ("cloud", cloud_routes, cloud_answers)]:
        assert len(routes_rows) == 30 and len(answer_rows) == 12
        assert sum(r["intent"] == r["actual"] for r in routes_rows) == summary[f"{name}_routes"]["correct"]
        for key in ["refs_valid", "supported", "fact"]:
            assert sum(r[key] for r in answer_rows) == summary[f"{name}_answers"][key]
        assert sum(joint(r) for r in answer_rows) == summary[f"{name}_answers"]["joint"]
    overview(summary, baseline)
    retrieval(summary, baseline)
    routes(local_routes, cloud_routes)
    answers(summary)
    cases(local_answers, cloud_answers)
    latency(local_routes, cloud_routes, local_answers, cloud_answers)
    build_page()
    print("已生成 answer/figures 下的 6 组 SVG/PNG 图及 answer/REPORT.html，无模型调用。")


if __name__ == "__main__":
    main()
