import ast
import hashlib
import json
import unittest

import export_policy as ep


class Policy(unittest.TestCase):
    def setUp(self):
        self.m = json.loads((ep.ROOT / "MANIFEST.json").read_bytes())
        self.files = {p: (ep.ROOT / p).read_bytes() for p in (ep.ENTRY, ep.LIVE)}

    def test_portable_scope(self):
        tree = ast.parse(ep.project("0" * 40, self.m, self.files))
        data = {n.targets[0].id: ast.literal_eval(n.value)
                for n in tree.body if isinstance(n, ast.Assign)}
        self.assertEqual(hashlib.sha256(data["POLICY"].encode()).hexdigest(),
                         data["POLICY_SHA256"])
        self.assertNotIn("SKILL.md", data["POLICY"])
        self.assertNotIn("30%", data["POLICY"])
        self.assertIn("P7", data["TARGETS"])

    def test_drift(self):
        self.files[ep.ENTRY] += b"!"
        with self.assertRaisesRegex(ValueError, "manifest"):
            ep.project("", self.m, self.files)

    def test_missing_target(self):
        self.files[ep.LIVE] = self.files[ep.LIVE].replace(b"| P6 |", b"| P5 |")
        self.m["sha256"][ep.LIVE] = hashlib.sha256(self.files[ep.LIVE]).hexdigest()
        with self.assertRaisesRegex(ValueError, "coverage"):
            ep.project("", self.m, self.files)
