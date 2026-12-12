from pathlib import Path
import unittest

import benchmark as b


class Paired(unittest.TestCase):
    def setUp(self):
        self.data = b.load(Path(__file__).resolve().parents[1] / "examples/pairs.json")

    def test_pair(self):
        row = b.summarize(self.data)["pairs"]["long->short"]
        self.assertEqual(row["exact"]["up"], ["x"])
        self.assertEqual(row["exact"]["down"], ["y"])
        self.assertEqual(row["both_valid"]["n"], 1)
        self.assertEqual(row["exact"]["p"], 1)

    def test_no_silent_drop(self):
        self.data["records"].pop()
        self.assertEqual(b.summarize(self.data)["arms"]["short"]["valid"], 1)
        self.assertEqual(b.summarize(self.data)["arms"]["short"]["n"], 2)

    def test_duplicates(self):
        self.data["records"].append(self.data["records"][0])
        with self.assertRaises(ValueError):
            b.summarize(self.data)

    def test_usage(self):
        self.data["records"][0]["usage"] = dict(prompt=400, cached=300, output=100, thinking=80)
        row = b.summarize(self.data)["arms"]["long"]
        self.assertEqual([row["uncached"],row["usage_count"],row["output"]],[100,1,100])
        self.data["records"][0]["usage"]["cached"] = 401
        with self.assertRaises(ValueError):
            b.summarize(self.data)

    def test_sign(self):
        self.assertEqual(b.exact_sign(0,0), 1)
        self.assertEqual(b.exact_sign(6,0), 0.03125)
        self.assertEqual(b.exact_sign(2,14), 274/65536)

    def test_validation(self):
        key = dict(values=[123.456], bits="011")
        for v in (True, float("nan"), float("inf"), "123.456"):
            self.assertFalse(b.grade(key, dict(key, values=[v]))["valid"])
        a = dict(key, values=[123.5])
        self.assertFalse(b.grade(key, a)["exact"])
        self.assertTrue(b.grade(key, a, digits=4)["exact"])
        self.assertFalse(b.grade(key, dict(key, bits="11"))["valid"])

    def test_unmetered(self):
        self.assertIsNone(b.summarize(self.data)["arms"]["short"]["uncached"])

    def test_bad_contrast(self):
        for contrast in ([["short", "short"]], [["short","x"]], [self.data["arms"]]*2):
            with self.assertRaises(ValueError):
                b.summarize(dict(self.data, pairs=contrast))
