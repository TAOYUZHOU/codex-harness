"""Audit paired, open-ended experiments after independent verification."""
import argparse
import json
import math
from benchmark import load


def distinct(seq):
    return (isinstance(seq, list) and seq and
            all(isinstance(x, str) and x.strip() for x in seq) and
            len(set(seq)) == len(seq))


def status(row):
    if not row:
        return "missing"
    if row.get("state") in ("infra", "no_submission"):
        return row["state"]
    if row.get("state") != "submitted":
        raise ValueError("invalid state")
    for k in ("experiment", "replay", "review"):
        if type(row.get(k)) is not bool:
            raise ValueError("three explicit checks required")
    if not isinstance(row.get("evidence"), str) or not row["evidence"].strip():
        raise ValueError("evidence reference required")
    if not row["experiment"]:
        return "unverified"
    if not row["replay"]:
        return "failed_replay"
    return "pass" if row["review"] else "failed_review"


def costs(rows, n):
    keys = ("prompt", "cached", "output", "thinking")
    tally = dict.fromkeys(keys, 0)
    known = calls = 0
    for row in rows:
        if not isinstance(row.get("calls"), list) or not row["calls"]:
            raise ValueError("record attempts, using null for an unmetered call")
        for u in row["calls"]:
            calls += 1
            if u is None:
                continue
            if (not all(type(u.get(k)) is int and u[k] >= 0 for k in keys)
                    or u["cached"] > u["prompt"] or u["thinking"] > u["output"]):
                raise ValueError("bad token receipt")
            for k in keys:
                tally[k] += u[k]
            known += 1
    count = sum(status(r) == "pass" for r in rows)
    total = tally["prompt"] + tally["output"]
    complete = known == calls and len(rows) == n
    return dict(attempts=calls, metered=known, complete=complete, passed=count,
                observed=tally if known else None, observed_tokens=total if known else None,
                tokens_per_pass=total/count if complete and count else None)


def compare(data):
    arms, tasks = data["arms"], data["tasks"]
    if not distinct(arms) or len(arms) < 2 or not distinct(tasks):
        raise ValueError("planned arms and tasks must be distinct")
    cells = {}
    for row in data["records"]:
        a, t = row["arm"], row["task"]
        if a not in arms or t not in tasks or (a, t) in cells:
            raise ValueError("unplanned or duplicate trial")
        cells[a, t] = row
    entries = {a: {t: status(cells.get((a,t))) for t in tasks} for a in arms}
    totals = {a: costs([cells[a,t] for t in tasks if (a,t) in cells], len(tasks)) for a in arms}
    pairs = []
    for i, a in enumerate(arms):
        for b in arms[i+1:]:
            report = {k: [] for k in ("up","down","both_pass","both_fail","incomplete","infra")}
            for t in tasks:
                x,y = entries[a][t], entries[b][t]
                if {x,y} & {"missing","infra"}:
                    key = "infra"
                elif "no_submission" in (x,y):
                    key = "incomplete"
                elif x == y == "pass":
                    key = "both_pass"
                elif x == "pass":
                    key = "down"
                elif y == "pass":
                    key = "up"
                else:
                    key = "both_fail"
                report[key].append(t)
            pairs.append(dict(left=a, right=b, **report))
    return dict(cells=entries, costs=totals, pairs=pairs)


def payback(fixed, before, after, quality_gate):
    """Common cost units, for the same delivered workload and quality."""
    if type(quality_gate) is not bool or not all(
            type(x) in (float,int) and math.isfinite(x) and x >= 0
            for x in (fixed,before,after)):
        raise ValueError("invalid costs or quality gate")
    if not quality_gate or before <= after:
        return None
    return math.ceil(fixed/(before-after))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    print(json.dumps(compare(load(parser.parse_args().path)), indent=2, ensure_ascii=False))
