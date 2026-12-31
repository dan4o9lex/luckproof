"""Run with: python3 -m unittest discover tests   (no packages needed)"""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server")
sys.path.insert(0, ROOT)
import leakage  # noqa: E402
import server  # noqa: E402
import stats  # noqa: E402

A, B = [0.80, 0.81, 0.79, 0.80, 0.82], [0.86, 0.87, 0.85, 0.88, 0.86]


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["LUCKPROOF_DB"] = self.path("new folder/runs.db")

    def path(self, name, text=None):
        p = os.path.join(self.tmp.name, name)
        if text is not None:
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)
        return p

    def call(self, tool, **args):
        r = server.handle({"method": "tools/call", "params": {"name": tool, "arguments": args}})
        text = r["content"][0]["text"]
        return (True, text) if r["isError"] else (False, json.loads(text))

    def ok(self, tool, **args):
        bad, out = self.call(tool, **args)
        self.assertFalse(bad, out)
        return out

    def refused(self, words, tool, **args):
        bad, out = self.call(tool, **args)
        self.assertTrue(bad, out)
        self.assertIn(words, out)

    def log(self, variant, scores, experiment="exp", eval_set="v1", **extra):
        self.ok(
            "log_run",
            experiment=experiment,
            variant=variant,
            metric="acc",
            scores=scores,
            seeds=list(range(len(scores))),
            eval_set=eval_set,
            config={"prompt": variant},
            **extra,
        )

    def verify(self, **extra):
        args = {
            "higher_is_better": True,
            "experiment": "exp",
            "baseline": "a",
            "candidate": "b",
            "metric": "acc",
        }
        return self.ok("verify_claim", **{**args, **extra})


class Statistics(unittest.TestCase):
    """Expected values were computed with SciPy."""

    def test_known_values(self):
        self.assertAlmostEqual(stats.t_two_sided_p(2.0, 10), 0.07338803477074039, places=12)
        self.assertAlmostEqual(stats.t_critical(0.05, 4), 2.7764451051977987, places=9)
        self.assertAlmostEqual(stats.binomial_two_sided(5, 20), 0.004077315330505371, places=12)

    def test_large_samples_stay_fast_and_finite(self):
        self.assertGreater(stats.binomial_two_sided(500_000, 500_100), 0.9)
        self.assertLess(stats.binomial_two_sided(400_000, 600_000), 1e-9)

    def test_rounding_noise_is_not_variation_but_tiny_scores_are(self):
        self.assertIsNone(stats.welch([0.1 + 0.2] * 3, [0.3] * 3, 0.05))
        self.assertIsNotNone(stats.welch([1e-15, 2e-15, 3e-15], [5e-15, 6e-15, 7e-15], 0.05))


class Verdicts(Case):
    def scores(self, a, b, better=True, **extra):
        return self.ok("verify_claim", higher_is_better=better, baseline_scores=a, candidate_scores=b, **extra)

    def test_each_verdict(self):
        self.assertEqual(self.scores(A, B)["verdict"], "supported")
        self.assertEqual(self.scores(B, A)["verdict"], "worse")
        self.assertEqual(self.scores(B, A, better=False)["verdict"], "supported")
        self.assertEqual(self.scores(A, B, min_effect=0.5)["verdict"], "real_but_small")
        self.assertEqual(self.scores([1, 2, 3], [1, 2, 4])["verdict"], "not_supported")
        self.assertEqual(self.scores([1, 2], [3, 4])["verdict"], "insufficient_evidence")
        self.assertEqual(self.scores([0.8] * 5, [0.9] * 5)["verdict"], "insufficient_evidence")

    def test_trying_many_variants_raises_the_bar(self):
        a, b = [0, 1, 2, 3, 4], [2.5, 3.5, 4.5, 5.5, 6.5]
        self.assertEqual(self.scores(a, b)["verdict"], "supported")
        self.assertEqual(self.scores(a, b, variants_tried=20)["verdict"], "not_supported")

    def test_counts(self):
        args = {"higher_is_better": True, "baseline_total": 200, "candidate_total": 200}
        r = self.ok("verify_claim", baseline_correct=162, candidate_correct=168, **args)
        self.assertEqual(r["verdict"], "not_supported")
        r = self.ok("verify_claim", baseline_correct=0, candidate_correct=0, **args)
        self.assertEqual(r["verdict"], "not_supported")
        self.refused("between 0 and total", "verify_claim", baseline_correct=201, candidate_correct=1, **args)

    def test_paired_answers(self):
        r = self.scores([1] * 50 + [0] * 20 + [1] * 5, [1] * 50 + [1] * 20 + [0] * 5, paired=True)
        self.assertEqual(r["verdict"], "supported")
        self.assertIn("McNemar", r["test"])
        self.refused(
            "same length",
            "verify_claim",
            higher_is_better=True,
            baseline_scores=[1, 2, 3],
            candidate_scores=[1, 2],
            paired=True,
        )

    def test_exactly_one_source(self):
        self.refused("exactly one source", "verify_claim", higher_is_better=True)
        self.refused("exactly one source", "verify_claim", higher_is_better=True, experiment="x", baseline_scores=A)


class Log(Case):
    def test_supported_from_log_and_names_ignore_case(self):
        self.log("a", A, experiment="ÉXP")
        self.log("b", B, experiment="éxp ")
        r = self.verify(experiment="Éxp", candidate="B")
        self.assertEqual((r["verdict"], r["settings_changed"], r.get("flags")), ("supported", ["prompt"], None))

    def test_weak_comparisons_are_flagged(self):
        self.log("a", A)
        self.log("b", B)
        self.ok("log_run", experiment="exp", variant="b", status="failed", notes="out of memory")
        self.ok("log_run", experiment="exp", variant="c", status="abandoned")
        self.ok(
            "log_run",
            experiment="exp",
            variant="b",
            metric="acc",
            scores=[0.9],
            seeds=[0],
            eval_set="v1",
            config={"prompt": "b", "temp": 1},
        )
        r = self.verify()
        flags = " ".join(r["flags"])
        self.assertEqual((r["variants_tried"], r["candidate"]["n"]), (2, 5))
        for words in ("failed, abandoned", "repeats a seed", "settings differ", "Settings vary"):
            self.assertIn(words, flags)

    def test_different_tests_are_not_comparable(self):
        self.log("a", A)
        self.log("b", B, eval_set="v2")
        self.assertEqual(self.verify()["verdict"], "not_comparable")

    def test_pairing_uses_shared_seeds(self):
        self.log("a", A)
        self.log("b", B[:4])
        r = self.verify(paired=True)
        self.assertEqual((r["test"], r["candidate"]["n"]), ("paired t-test", 4))

    def test_voided_runs_stay_visible_but_do_not_count(self):
        self.log("a", A)
        self.log("b", B + [0.1])
        self.ok("void_run", run_id=11, reason="wrong file")
        r = self.verify()
        self.assertEqual(r["candidate"]["n"], 5)
        self.assertIn("voided", " ".join(r["flags"]))
        reasons = [x.get("void_reason") for x in self.ok("search_runs")["runs"]]
        self.assertIn("wrong file", reasons)
        self.refused("No run", "void_run", run_id=999, reason="x")

    def test_search_is_short(self):
        self.log("a", A, notes="warmup helped")
        self.log("b", B, notes="warmup helped")
        self.ok("log_run", experiment="exp", variant="c", status="failed", notes="n" * 500)
        r = self.ok("search_runs", query="WARMUP")
        self.assertEqual(r["all"]["notes"], "warmup helped")
        self.assertEqual([(x["variant"], x["ids"]) for x in r["runs"]], [("b", "6-10"), ("a", "1-5")])
        self.assertEqual(self.ok("search_runs", query="nothing here")["runs"], [])
        failed = self.ok("search_runs", status="failed")["runs"][0]
        self.assertEqual((failed["status"], len(failed["notes"])), ("failed", 163))
        self.assertEqual(self.ok("search_runs", limit=1)["more"], 2)

    def test_detail_gives_full_runs_but_is_capped(self):
        self.log("a", A)
        r = self.ok("search_runs", detail=True)
        self.assertEqual((len(r["runs"]), r["runs"][0]["seed"]), (5, "4"))
        for _ in range(8):
            self.ok("log_run", experiment="big", variant="a", status="failed", config={"x": "y" * 15_000})
        self.assertGreater(self.ok("search_runs", experiment="big", detail=True)["more"], 0)
        self.assertLess(len(json.dumps(self.ok("search_runs", experiment="big"))), 300)

    def test_batches_are_all_or_nothing(self):
        base = {"experiment": "e", "variant": "v", "metric": "m"}
        self.refused("one seed per score", "log_run", **base, scores=[1, 2], seeds=[1])
        self.refused("valid number", "log_run", **base, scores=[1, "2"])
        self.assertEqual(self.ok("search_runs")["runs"], [])
        self.assertEqual(self.ok("log_run", **base, scores=[1, 2])["missing"], ["seeds", "eval_set", "config"])

    def test_limits_are_hidden_but_enforced(self):
        shown = json.dumps(server.handle({"method": "tools/list"}))
        self.assertNotIn("maxLength", shown)
        self.refused("too long", "search_runs", query="x" * 5001)


class Security(Case):
    def test_sql_in_names_is_just_text(self):
        evil = "x'; DROP TABLE runs; --"
        self.log(evil, A, experiment=evil)
        self.assertEqual(self.ok("search_runs", experiment=evil)["runs"][0]["n"], 5)

    @unittest.skipIf(os.name == "nt", "POSIX permissions")
    def test_log_is_private(self):
        self.log("a", A)
        db = os.environ["LUCKPROOF_DB"]
        self.assertEqual(stat.S_IMODE(os.stat(db).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(db)).st_mode), 0o700)

    def test_bad_arguments_are_refused(self):
        base = {"experiment": "e", "variant": "v", "metric": "m"}
        self.refused("Unknown argument", "log_run", **base, scores=[1], extra=1)
        self.refused("Missing argument", "log_run", experiment="e")
        self.refused("valid number", "log_run", **base, scores=["0.9"])
        self.refused("valid number", "log_run", **base, scores=[True])
        self.refused("valid number", "log_run", **base, scores=[float("nan")])
        self.refused("too long", "log_run", **base, scores=[1], notes="x" * 5001)
        self.refused("over 20,000", "log_run", **base, scores=[1], config={"x": "y" * 20_001})
        self.refused("one of", "log_run", **base, status="great")
        self.refused("above 0", "verify_claim", higher_is_better=True, baseline_scores=A, candidate_scores=B, alpha=0)
        self.refused("Unknown tool", "rm")

    def test_damaged_or_newer_log(self):
        os.environ["LUCKPROOF_DB"] = self.path("bad.db", "not a database " * 100)
        self.refused("Can't use the experiment log", "search_runs")

    def test_leakage_reads_only_data_files(self):
        self.refused("Unsupported file type", "check_leakage", train_path="/etc/passwd", test_path="/etc/passwd")
        txt = self.path("a.txt", "hello world")
        os.mkdir(self.path("dir.txt"))
        self.refused("Not a file", "check_leakage", train_path=txt, test_path=self.path("dir.txt"))
        if os.name != "nt":
            os.symlink("/etc/passwd", self.path("link.txt"))
            self.refused("Unsupported file type", "check_leakage", train_path=txt, test_path=self.path("link.txt"))

    def test_server_survives_bad_input(self):
        lines = [
            "not json",
            "[1]",
            '{"id":1,"method":"nope"}',
            '{"method":"notifications/initialized"}',
            '{"id":2,"method":"tools/call","params":{"name":"log_run","arguments":'
            '{"experiment":"\\ud800","variant":"v","status":"failed"}}}',
            '{"id":3,"method":"tools/call","params":{"name":"log_run","arguments":'
            '{"experiment":"e","variant":"v","metric":"m","scores":[NaN]}}}',
            "[" * 100_000,
            '{"id":4,"method":"ping"}',
        ]
        out = subprocess.run(
            [sys.executable, "-B", os.path.join(ROOT, "server.py")],
            input="\n".join(lines),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        replies = [json.loads(x) for x in out.stdout.splitlines()]
        self.assertEqual((len(replies), replies[-1]["result"], out.stderr), (7, {}, ""))


class Leakage(Case):
    DOC = "the quick brown fox jumps over the lazy dog while seven green birds sing loudly at dawn"

    def check(self, train, test, **extra):
        return leakage.check(self.path("train.jsonl", train), self.path("test.jsonl", test), field="t", **extra)

    def test_exact_near_and_clean(self):
        near = self.DOC.replace("dawn", "dusk")
        clean = "an entirely different sentence about oceans and mountains with nothing copied from anywhere else"
        test = "\n".join(json.dumps({"t": t}) for t in (self.DOC.upper() + "!", near, clean, "short text", None))
        r = self.check(json.dumps({"t": self.DOC}), test)
        self.assertEqual((r["exact_matches"], r["near_matches"], r["test_examples"]), (1, 1, 4))

    def test_helpful_errors(self):
        with self.assertRaisesRegex(ValueError, "Line 2"):
            self.check('{"t":"a b"}', '{"t":"a"}\n{oops')
        with self.assertRaisesRegex(ValueError, "No readable text"):
            self.check('{"t":"a"}', '{"other":"a"}')


if __name__ == "__main__":
    unittest.main()
