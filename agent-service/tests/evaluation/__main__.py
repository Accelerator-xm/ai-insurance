"""python -m tests.evaluation <stage>，在 agent-service 目录运行。"""

import argparse
import asyncio


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage",
        choices=["snapshot", "retrieve", "score", "agent", "integrity", "charts", "project", "project-agent"],
    )
    stage = parser.parse_args().stage
    if stage == "snapshot":
        from .corpus import mupdf, parse_pdf, snapshot

        snapshot()
        mupdf()
        parse_pdf()
    elif stage == "retrieve":
        from .retrieval import rerank, retrieve

        retrieve()
        rerank()
    elif stage == "score":
        from .score import score

        score()
    elif stage in ("agent", "project-agent"):
        from .agent_eval import run

        run(local=stage == "agent")
    elif stage == "integrity":
        from .corpus import RESULTS, save
        from .integrity import recovery, references

        save(RESULTS / "integrity.json", {**references(), **asyncio.run(recovery())})
    elif stage == "project":
        from .retrieval import project

        asyncio.run(project())
    else:
        from .charts import render

        render()


if __name__ == "__main__":
    main()
