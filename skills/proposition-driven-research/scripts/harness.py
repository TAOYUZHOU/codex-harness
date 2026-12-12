"""Local research records. Python 3.10+, standard library only."""
import argparse
import json
import math
from pathlib import Path
import sys


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_fields(items):
    obj = {}
    for key, value in items:
        require(key not in obj, f"duplicate key {key}")
        obj[key] = value
    return obj


def decode(text):
    return json.loads(text, object_pairs_hook=unique_fields,
                      parse_constant=lambda x: require(False, f"invalid number {x}"))


def read(path):
    return decode(path.read_text(encoding="utf-8"))


def fields(row, *keys):
    require(isinstance(row, dict), "expected object")
    for key in keys:
        require(isinstance(row.get(key), str) and row[key].strip(), f"missing text {key}")


def names(items):
    require(isinstance(items, list) and all(isinstance(x, str) and x.strip() for x in items),
            "expected list of nonempty IDs")
    require(len(set(items)) == len(items), "duplicate IDs")
    return set(items)


def number(x):
    require(type(x) in (int, float) and math.isfinite(x), f"expected finite number: {x}")
    return x


def index(rows):
    require(isinstance(rows, list), "expected list")
    result = {}
    for row in rows:
        fields(row, "id")
        require(row["id"] not in result, f"duplicate ID {row['id']}")
        result[row["id"]] = row
    return result


def metric(m):
    fields(m, "kind")
    kind = m["kind"]
    if kind in ("cumulative", "snapshot", "best"):
        require(isinstance(m.get("points"), list) and m["points"], "missing checkpoints")
        last = None
        previous = None
        for point in m["points"]:
            t = number(point["at"])
            require(t >= 0 and (last is None or t > last), "unordered checkpoints")
            last = t
            if kind == "best":
                value = number(point["score"])
                direction = m["direction"]
                require(direction in ("min", "max"), "expected min/max")
                if previous is not None:
                    require(value >= previous if direction == "max" else value <= previous,
                            f"best regressed at {t}")
            else:
                value = names(point["ids"])
                if kind == "cumulative" and previous is not None:
                    require(previous <= value, f"lost at {t}: {sorted(previous - value)}")
            previous = value
    elif kind == "split":
        train, test = names(m["train"]), names(m["test"])
        require(train and test and not train & test, f"empty or leaking split {sorted(train & test)}")
    elif kind == "ranking":
        population = names(m["targets"])
        groups = [names(m[k]) for k in ("win", "loss", "tie", "missing")]
        require(population and set.union(*groups) == population
                and sum(map(len, groups)) == len(population), "ranking denominator mismatch")
    elif kind == "budget":
        require(0 <= number(m["used"]) <= number(m["limit"]), "budget exceeded or negative")
    elif kind == "gradient":
        expected = names(m["required"])
        require(expected and isinstance(m["norms"], dict), "missing gradient groups")
        for group in expected:
            require(number(m["norms"][group]) > 0, f"zero gradient: {group}")
    elif kind == "control":
        left, right = m["a"], m["b"]
        require(isinstance(left, dict) and isinstance(right, dict), "invalid control arms")
        changed = {k for k in left.keys() | right.keys()
                   if k not in left or k not in right or
                   json.dumps(left[k], sort_keys=True) != json.dumps(right[k], sort_keys=True)}
        require(changed and changed == names(m["vary"]), f"control changed: {sorted(changed)}")
    else:
        raise ValueError(f"unknown metric {kind}")


def initialize(root):
    root.mkdir(mode=0o700, exist_ok=False)
    for sub in ("evidence", "archive"):
        (root / sub).mkdir(mode=0o700)
    state = {"schema": 2, "goal": "unset", "owner": "unset", "stage": "planning",
             "next": "define scope", "blockers": [], "active": []}
    for name, data in (("state", state), ("decisions", []), ("propositions", [])):
        (root / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    (root / "experiments.jsonl").touch()
    (root / ".gitignore").write_text("*\n", encoding="utf-8")


def status(root):
    state = read(root / "state.json")
    fields(state, "goal", "owner", "stage", "next")
    require(state["schema"] == 2, "unsupported schema")
    names(state["blockers"])
    decisions = index(read(root / "decisions.json"))
    for key, item in decisions.items():
        fields(item, "decision", "status", "reason")
        require(item["status"] in ("accepted", "pending", "rejected", "deferred", "superseded"),
                f"unknown decision status: {key}")
        if item["status"] == "superseded":
            require(item["by"] != key and item["by"] in decisions and
                    decisions[item["by"]]["status"] == "accepted", f"bad replacement for {key}")
    for key in names(state["active"]):
        require(decisions.get(key, {}).get("status") == "accepted", f"inactive decision {key}")
    return {"state": state, "decisions": {k: [v["status"], v["decision"]] for k,v in decisions.items()}}


def validate(root, required=()):
    status(root)
    claims = index(read(root / "propositions.json"))
    lines = (root / "experiments.jsonl").read_text(encoding="utf-8").splitlines()
    runs = index([decode(line) for line in lines if line.strip()])
    for key, run in runs.items():
        fields(run, "contract", "source")
        require(isinstance(run["metrics"], list) and run["metrics"], f"no metrics {key}")
        for m in run["metrics"]:
            try:
                metric(m)
            except (ValueError, KeyError, TypeError) as issue:
                raise ValueError(f"{key}: {issue}") from issue
    for key, p in claims.items():
        fields(p, "claim", "scope", "criterion", "bits")
        require(type(p["version"]) is int and p["version"] > 0, f"bad version {key}")
        deps = names(p["depends"])
        require(deps <= claims.keys(), f"missing premise {key}")
        require(isinstance(p["evidence"], list), f"bad evidence {key}")
        claim_type = p.get("claim_type", "descriptive")
        required_kind = {"causal": "intervention", "external": "independent",
                         "implementation": "implementation", "deductive": "definition",
                         "descriptive": None}
        require(claim_type in required_kind, f"unknown claim type {key}")
        sides = set()
        support_kinds = set()
        for ev in p["evidence"]:
            fields(ev, "kind", "side", "ref")
            require(ev["kind"] in ("definition", "implementation", "observation",
                    "intervention", "independent", "counterexample"), f"bad evidence type {key}")
            require(ev["side"] in ("support", "refute"), f"bad evidence side {key}")
            require(ev["kind"] != "counterexample" or ev["side"] == "refute",
                    "counterexample must refute")
            if ev["kind"] == "intervention":
                fields(ev, "control")
            if ev["kind"] == "independent":
                fields(ev, "isolation")
            if ev["ref"].startswith("run:"):
                require(ev["ref"][4:] in runs, f"unknown run {key}")
            else:
                file = (root / ev["ref"]).resolve()
                require(file.is_relative_to(root.resolve() / "evidence") and
                        file.is_file() and file.stat().st_size, f"missing local evidence {key}")
            if ev["side"] == "support":
                support_kinds.add(ev["kind"])
            sides.add(ev["side"])
        if support_kinds and required_kind[claim_type]:
            require(required_kind[claim_type] in support_kinds,
                    f"{key}: support requires {required_kind[claim_type]}")
        bits = "".join(str(int(k in sides)) for k in ("support", "refute"))
        require(p["bits"] == bits, f"{key}: evidence implies {bits}")
        if bits in ("00", "11"):
            fields(p, "reason")
    ready = {}
    visiting = set()

    def visit(k):
        if k in ready:
            return ready[k]
        require(k not in visiting, f"cycle at {k}")
        visiting.add(k)
        pre = [visit(d) for d in claims[k]["depends"]]
        visiting.remove(k)
        ready[k] = claims[k]["bits"] == "10" and all(pre)
        return ready[k]

    for k in claims:
        visit(k)
    for k in required:
        require(ready.get(k), f"blocked or unknown claim {k}")
    return {"runs": len(runs), "bits": {k: v["bits"] for k,v in claims.items()},
            "supported_with_premises": ready}


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Metrics: cumulative/snapshot points[{at,ids}], best direction=min|max points[{at,score}], "
        "budget used/limit, split train/test, ranking targets/win/loss/tie/missing, "
        "gradient required/norms, control a/b/vary. IDs are unique strings."))
    parser.add_argument("command", choices=["init", "status", "check", "metric"])
    parser.add_argument("path", type=Path, help="project directory or a metric JSON file (- for stdin)")
    parser.add_argument("--require", action="append", default=[], help="check only: require supported claim")
    args = parser.parse_args()
    if args.require and args.command != "check":
        parser.error("--require is only available for check")
    try:
        root = args.path / ".research"
        if args.command == "metric":
            metric(decode(sys.stdin.read()) if str(args.path) == "-" else read(args.path))
            result = {"valid": True}
        elif args.command == "init":
            initialize(root)
            result = status(root)
        elif args.command == "status":
            result = status(root)
        else:
            result = validate(root, args.require)
        print(json.dumps(result, ensure_ascii=False))
    except (ValueError, OSError, KeyError, TypeError, OverflowError, RecursionError) as error:
        parser.exit(1, f"check failed: {error}\n")


if __name__ == "__main__":
    main()
