from pathlib import Path
import unittest
import trials as t


class Trials(unittest.TestCase):
    def setUp(self):
        self.d=t.load(Path(__file__).resolve().parents[1]/"examples/trials.json")
        self.r=self.d["records"]

    def test_pair(self):
        s=t.compare(self.d)
        self.assertEqual(s["pairs"][0]["up"],["one"])
        self.assertEqual(s["pairs"][0]["infra"],["two"])
        self.assertIsNone(s["costs"]["full"]["tokens_per_pass"])
        self.assertEqual(s["costs"]["lean"]["tokens_per_pass"],670)

    def test_reversal(self):
        self.d["arms"].reverse()
        self.assertEqual(t.compare(self.d)["pairs"][0]["down"],["one"])

    def test_missing(self):
        self.r.pop()
        self.assertEqual(t.compare(self.d)["cells"]["lean"]["two"],"missing")
        self.assertIsNone(t.compare(self.d)["costs"]["lean"]["tokens_per_pass"])

    def test_delivery(self):
        self.r[0]["state"]="no_submission"
        self.assertEqual(t.compare(self.d)["pairs"][0]["incomplete"],["one"])

    def test_no_evidence(self):
        for field,v in [("experiment","true"),("evidence",""),("review",1)]:
            with self.assertRaises(ValueError):
                t.status(dict(self.r[1],**{field:v}))

    def test_review(self):
        self.r[1]["review"]=False
        self.assertEqual(t.compare(self.d)["cells"]["lean"]["one"],"failed_review")
        self.r[1]["experiment"]=False
        self.assertEqual(t.compare(self.d)["cells"]["lean"]["one"],"unverified")

    def test_duplicate(self):
        self.r.append(self.r[0])
        with self.assertRaises(ValueError):
            t.compare(self.d)

    def test_meter(self):
        self.r[1]["calls"][0]["cached"]=1000
        with self.assertRaises(ValueError):
            t.compare(self.d)

    def test_payback(self):
        self.assertEqual(t.payback(123,100,90,True),13)
        self.assertIsNone(t.payback(123,100,90,False))
        self.assertIsNone(t.payback(123,100,101,True))
        with self.assertRaises(ValueError):
            t.payback(float("nan"),100,0,True)
