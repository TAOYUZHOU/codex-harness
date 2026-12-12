"""Paired evaluation of frozen responses. No network, task execution or model calls."""
import argparse
import json
import math
import statistics
from pathlib import Path


def unique(items):
    out = {}
    for name, value in items:
        if name in out:
            raise ValueError(f"duplicate JSON key {name}")
        out[name] = value
    return out


def load(path):
    return json.loads(Path(path).read_text(encoding="utf8"), object_pairs_hook=unique)


def finite(v):
    return type(v) in (float, int) and math.isfinite(v)


def validate_answer(a):
    return (isinstance(a, dict) and isinstance(a.get("bits"), str)
            and bool(a["bits"]) and set(a["bits"]) <= {"0", "1"}
            and isinstance(a.get("values"), list) and all(finite(v) for v in a["values"]))


def grade(key, answer, tol=0.0001, digits=None):
    if not validate_answer(key) or not finite(tol) or tol < 0:
        raise ValueError("invalid answer key or tolerance")
    if digits is not None and (type(digits) is not int or digits < 1):
        raise ValueError("invalid precision")
    valid = (validate_answer(answer) and all(len(answer[f]) == len(key[f])
                                            for f in ("values", "bits")))
    checks, numbers = [], []
    for i, v in enumerate(key["values"]):
        width = tol
        if digits and v:
            width = max(width, 0.5 * 10 ** (math.floor(math.log10(abs(v))) + 1 - digits))
        numbers.append(valid and abs(answer["values"][i] - v) <= width + 1e-12)
    for i, bit in enumerate(key["bits"]):
        checks.append(valid and bit == answer["bits"][i])
    return dict(valid=valid, exact=all(numbers + checks), numerical=valid and all(numbers),
                judgement=all(checks), points=sum(numbers + checks) / len(numbers + checks),
                missed_numbers=[i + 1 for i, ok in enumerate(numbers) if not ok],
                missed_claims=[i + 1 for i, ok in enumerate(checks) if not ok])


def exact_sign(wins, losses):
    n = wins + losses
    return min(1., 2 * sum(math.comb(n, i) for i in range(min(wins, losses)+1)) / (2 ** n))


def paired(left, right, field="exact"):
    if left.keys() != right.keys() or not left:
        raise ValueError("unmatched tasks")
    up = sorted(i for i in left if not left[i][field] and right[i][field])
    down = sorted(i for i in left if left[i][field] and not right[i][field])
    return dict(n=len(left), up=up, down=down, delta=(len(up)-len(down))/len(left),
                p=exact_sign(len(up), len(down)))


def summarize(data, *, digits=None):
    key = data["key"]
    arms = data["arms"]
    if (not isinstance(key, dict) or not key or not isinstance(arms, list) or len(arms) < 2
            or any(not isinstance(a, str) or not a.strip() for a in arms)
            or len(set(arms)) != len(arms)):
        raise ValueError("need distinct arms and nonempty keys")
    receipts = {}
    for row in data["records"]:
        k = row["arm"], row["task"]
        if k in receipts or k[0] not in arms or k[1] not in key:
            raise ValueError(f"duplicate or unplanned record {k}")
        receipts[k] = row
    report = dict(arms={}, pairs={}, tasks={})
    for a in arms:
        tasks = {}
        usage = dict(prompt=0, cached=0, output=0, thinking=0)
        times = []
        counted = 0
        for i, ref in key.items():
            row = receipts.get((a, i), {})
            tasks[i] = grade(ref, None if "error" in row else row.get("answer"),
                             data.get("tol", 0.0001), digits)
            if "usage" in row:
                u = row["usage"]
                if (not all(type(u[k]) is int and u[k] >= 0 for k in usage)
                        or u["cached"] > u["prompt"] or u["thinking"] > u["output"]):
                    raise ValueError("invalid usage")
                for k in usage:
                    usage[k] += u[k]
                counted += 1
            if "elapsed" in row:
                if not finite(row["elapsed"]) or row["elapsed"] < 0:
                    raise ValueError("bad time")
                times.append(row["elapsed"])
        report["tasks"][a] = tasks
        report["arms"][a] = dict(n=len(key), usage_count=counted, timed=len(times),
                                  median_seconds=statistics.median(times) if times else None,
                                  uncached=usage["prompt"] - usage["cached"], **usage,
                                  **{f:sum(t[f] for t in tasks.values())
                                     for f in ("valid","exact","numerical","judgement")},
                                  mean_points=statistics.mean(t["points"] for t in tasks.values()))
        if not counted:
            for field in (*usage, "uncached"):
                report["arms"][a][field] = None
    for a,b in data.get("pairs", zip(arms, arms[1:])):
        if a == b or a not in arms or b not in arms or a+"->"+b in report["pairs"]:
            raise ValueError("invalid or repeated contrast")
        left,right = report["tasks"][a],report["tasks"][b]
        common = [i for i in key if left[i]["valid"] and right[i]["valid"]]
        report["pairs"][a+"->"+b] = {
            **{f:paired(left,right,f) for f in ("exact","numerical","judgement")},
            "both_valid":paired({i:left[i] for i in common},{i:right[i] for i in common})
                         if common else None}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--digits", type=int, help="also allow half the last significant place")
    args = parser.parse_args()
    print(json.dumps(summarize(load(args.path), digits=args.digits), ensure_ascii=False,
                     allow_nan=False, indent=2))
