import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "skills/proposition-driven-research/scripts"
sys.path.insert(0, str(TOOL))
import harness as h


class Metrics(unittest.TestCase):
    def test_snapshot_vs_cumulative(self):
        row = {"kind": "snapshot", "points": [{"at": 1, "ids": ["a"]}, {"at": 2, "ids": ["b"]}]}
        h.metric(row)
        row["kind"] = "cumulative"
        with self.assertRaisesRegex(ValueError, "lost at 2"):
            h.metric(row)
        row["points"][1]["ids"].append("a")
        h.metric(row)

    def test_best(self):
        row = {"kind": "best", "direction": "min", "points": [
            {"at": 1, "score": -1}, {"at": 2, "score": -2}]}
        h.metric(row)
        row["direction"] = "max"
        with self.assertRaises(ValueError):
            h.metric(row)

    def test_invalid_inputs(self):
        for row in [
            dict(kind="budget", used=3, limit=2),
            dict(kind="budget", used=True, limit=1),
            dict(kind="gradient", required=["f"], norms={"f": 0}),
            dict(kind="gradient", required=["f"], norms={"f": float("nan")}),
            dict(kind="snapshot", points=[{"at": 1, "ids": ["a", "a"]}]),
            dict(kind="cumulative", points=[{"at": 2, "ids": []}, {"at": 1, "ids": []}]),
            dict(kind="split", train=["x"], test=["x"]),
            dict(kind="ranking", targets=["a","b"], win=["a"], loss=["a"], missing=[], tie=[]),
            dict(kind="control", a={"x": 1}, b={"x": 2, "extra": 1}, vary=["x"]),
            dict(kind="budget_typo"),
        ]:
            with self.subTest(row=row), self.assertRaises(ValueError):
                h.metric(row)

    def test_valid_metrics(self):
        for row in [
            dict(kind="budget", used=3, limit=3),
            dict(kind="gradient", required=["x"], norms={"x": 1e-14}),
            dict(kind="split", train=["a"], test=["b"]),
            dict(kind="ranking", targets=["a","b"], win=["a"], loss=[], missing=["b"], tie=[]),
            dict(kind="control", a={"x": 1}, b={"x": 2}, vary=["x"]),
        ]:
            h.metric(row)

    def test_reject_duplicate_keys(self):
        with self.assertRaises(ValueError):
            h.decode('{"x":1,"x":2}')

    def test_cli_failure(self):
        run = subprocess.run([sys.executable, TOOL / "harness.py", "metric", "-"],
                             input='{"kind":"budget","used":5,"limit":4}',
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 1)
        self.assertIn("budget", run.stderr)


class Memory(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / ".research"
        h.initialize(self.root)
        (self.root / "evidence/note").write_text("synthetic observation")
        self.ev = dict(kind="observation", side="support", ref="evidence/note")
        self.p = dict(id="A", claim="sample", scope="demo", criterion="pass", version=1,
                      depends=[], bits="10", evidence=[self.ev])

    def put(self, filename, obj):
        (self.root / filename).write_text(json.dumps(obj))

    def test_safe_init(self):
        with self.assertRaises(FileExistsError):
            h.initialize(self.root)
        self.assertEqual(h.validate(self.root)["runs"], 0)

    def test_rejected(self):
        st = h.status(self.root)["state"]
        st["active"] = ["D"]
        self.put("state.json", st)
        item = dict(id="D", decision="try", reason="evidence")
        for flag in ("pending", "deferred", "rejected"):
            self.put("decisions.json", [dict(item, status=flag)])
            with self.assertRaises(ValueError):
                h.validate(self.root)
        self.put("decisions.json", [dict(item, status="accepted")])
        h.validate(self.root)

    def test_blocked_dependency(self):
        for bits, events in [("00", []), ("01", [dict(self.ev, side="refute")]),
                             ("11", [self.ev, dict(self.ev, side="refute")])]:
            self.put("propositions.json", [dict(self.p, reason="test", bits=bits, evidence=events),
                                          dict(self.p, id="B", depends=["A"])])
            self.assertFalse(h.validate(self.root)["supported_with_premises"]["B"])
            with self.assertRaisesRegex(ValueError, "blocked"):
                h.validate(self.root, ["B"])

    def test_cycles_and_unknown(self):
        for dep in ["A", "missing"]:
            self.put("propositions.json", [dict(self.p, depends=[dep])])
            with self.assertRaises(ValueError):
                h.validate(self.root)

    def test_evidence(self):
        for bad in [dict(self.p, bits="01"), dict(self.p, evidence=[dict(self.ev, ref="run:missing")]),
                    dict(self.p, evidence=[dict(self.ev, ref="state.json")]),
                    dict(self.p, evidence=[dict(self.ev, kind="intervention")]),
                    dict(self.p, evidence=[dict(self.ev, kind="independent")])]:
            self.put("propositions.json", [bad])
            with self.assertRaises(ValueError):
                h.validate(self.root)
        self.put("propositions.json", [self.p])
        h.validate(self.root, ["A"])

    def test_observation_is_not_causation(self):
        claim = dict(self.p, claim_type="causal")
        self.put("propositions.json", [claim])
        with self.assertRaisesRegex(ValueError, "requires intervention"):
            h.validate(self.root, ["A"])
        claim["evidence"] = [dict(self.ev, kind="intervention", control="matched arm")]
        self.put("propositions.json", [claim])
        h.validate(self.root, ["A"])

    def test_run(self):
        self.put("propositions.json", [dict(self.p, evidence=[dict(self.ev, ref="run:sample")])])
        run = dict(id="sample", source="fixture", contract="v1",
                   metrics=[dict(kind="budget", used=1, limit=1)])
        self.put("experiments.jsonl", run)
        h.validate(self.root, ["A"])
        run["metrics"][0]["used"] = 3
        self.put("experiments.jsonl", run)
        with self.assertRaisesRegex(ValueError, "sample"):
            h.validate(self.root)
