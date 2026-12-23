import unittest

from tests.evaluation.charts import LABELS, scores, summarize
from tests.evaluation.corpus import ANSWER, PDF, RESULTS, cases, normalize, read
from tests.evaluation.score import fingerprint, measure


class EvaluationTest(unittest.TestCase):
    def test_multi_condition(self):
        evidence = ["住院前30日", "出院后30日"]
        self.assertEqual(measure(["住院前 30 日", "出院后３０日"], evidence)["rank"], 2)
        self.assertEqual(measure(["住院前 30 日"], evidence)["rank"], 0)
        self.assertEqual(measure(["住院前", "30日"], evidence[:1])["rank"], 0)

    def test_context_budget(self):
        result = measure(["甲" * 1500, "第二段"], ["第二段"])
        self.assertEqual(result["rank"], 2)
        self.assertEqual(result["hit1500"], 0)

    def test_sources(self):
        sources = read(RESULTS / "sources.json")
        for file in sources.values():
            self.assertEqual(fingerprint(PDF / file["file"]), file["pdf_sha256"])
        self.assertEqual(fingerprint(ANSWER / "cases.csv"), read(RESULTS / "run.json")["cases_sha256"])
        questions = read(RESULTS / "evidence.json")
        self.assertEqual(len(questions), len(cases()))
        for row, case in zip(questions, cases(), strict=True):
            self.assertEqual({key: row[key] for key in case}, case)
            self.assertEqual(len(row["pages"]), len(case["evidence"]))
            self.assertTrue(all(row["pages"]))
            self.assertEqual([normalize(s) for s in row["original"]], row["evidence"])

    def test_product_filter(self):
        for row in read(RESULTS / "filter.json"):
            self.assertEqual(row["filtered"], [row["expected"]] * 3)

    def test_agent_cases(self):
        self.assertEqual(fingerprint(ANSWER / "routes.csv"), read(RESULTS / "run.json")["routes_sha256"])
        routes = read(RESULTS / "routes.json")
        self.assertEqual(len(routes), 30)
        answers = read(RESULTS / "agent.json")
        self.assertEqual(len({a["id"] for a in answers}), 12)
        for row in answers:
            if row["supported"]:
                self.assertTrue(row["refs_valid"])
                self.assertTrue(row["cited"])

    def test_recompute(self):
        questions = read(RESULTS / "evidence.json")
        rows = scores()
        keys = {(r["id"], r["method"]) for r in rows}
        self.assertEqual(keys, {(q["id"], m) for q in questions for m in LABELS})
        self.assertEqual(len(rows), len(keys))
        for row in rows:
            self.assertLessEqual(int(row["rank"]), int(row["count"]))
            self.assertLessEqual(int(row["count"]), 3)
            self.assertFalse(row["rank"] == "0" and row["hit1500"] == "1")
        self.assertEqual(summarize(rows, questions), read(RESULTS / "summary.json"))


if __name__ == "__main__":
    unittest.main()
