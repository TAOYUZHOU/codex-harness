"""Install only the named Codex files. Default operation is read-only."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile

ROOT = Path(__file__).resolve().parent
FILES = (
    "skills/agent-cost-control/references/verification.md",
    "skills/agent-cost-control/SKILL.md",
    "skills/plain-language-tech-share/SKILL.md",
    "skills/solid-software-delivery/SKILL.md",
    "skills/proposition-driven-research/scripts/harness.py",
    "skills/proposition-driven-research/references/live.md",
    "skills/proposition-driven-research/SKILL.md",
    "skills/yuzhou-collaboration/SKILL.md",
    "AGENTS.md",
)


def digest(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


def target(home, name):
    path = home
    for part in Path(name).parts:
        path = path / part
        if path.is_symlink():
            raise ValueError(f"refusing symlink {path}")
    if path.exists() and not path.is_file():
        raise ValueError(f"not a regular file: {path}")
    return path


def current(path):
    if not path.exists():
        return None, None
    return path.read_bytes(), stat.S_IMODE(path.stat().st_mode)


def write(path, data, mode):
    if data is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fp:
        tmp = Path(fp.name)
        try:
            fp.write(data)
            fp.flush()
            os.fsync(fp.fileno())
            os.chmod(tmp, mode)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def payload():
    result = {}
    for name in FILES:
        source = "defaults/AGENTS.md" if name == "AGENTS.md" else name
        result[name] = target(ROOT, source).read_bytes()
    return result


def install(home, *, apply=False, replace=False, expected=None, rollback=None):
    home = home.expanduser().resolve()
    if home == ROOT or home.is_relative_to(ROOT):
        raise ValueError("keep installation and backups outside checkout")
    dest = {name: target(home, name) for name in FILES}
    before = {name: current(path) for name, path in dest.items()}
    if expected:
        baseline = json.loads(expected.read_text())
        for name, (data, _) in before.items():
            if digest(data) != (baseline[name] or {}).get("sha256"):
                raise ValueError(f"baseline changed: {name}")
    if rollback:
        folder = rollback.resolve()
        record = json.loads((folder / "receipt.json").read_text())
        if record["home"] != str(home) or not set(record["files"]) <= set(FILES):
            raise ValueError("backup does not match this target")
        updates = {}
        for name, info in record["files"].items():
            now, mode = before[name]
            if digest(now) != info["installed"] or mode != info["installed_mode"]:
                raise ValueError(f"changed after install: {name}")
            old = target(folder, name).read_bytes() if info["old"] is not None else None
            if digest(old) != info["old"]:
                raise ValueError(f"bad backup: {name}")
            updates[name] = (old, info["mode"])
    else:
        updates = {k: (v, before[k][1] if before[k][0] is not None else 0o600)
                   for k, v in payload().items() if before[k][0] != v}
    report = {"home": str(home), "changed": list(updates), "applied": False}
    if not apply or not updates:
        return report
    if not rollback and not replace and any(before[k][0] is not None for k in updates):
        raise ValueError("existing files differ: review plan and use --replace")
    base = home / "harness-backups"
    if base.is_symlink():
        raise ValueError("backup directory is a symlink")
    folder = base / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    folder.mkdir(parents=True, mode=0o700)
    files = {}
    for name, (data, mode) in updates.items():
        old, old_mode = before[name]
        if old is not None:
            write(folder / name, old, 0o600)
        files[name] = {"old": digest(old), "mode": old_mode, "installed": digest(data),
                       "installed_mode": mode}
    receipt = json.dumps({"home": str(home), "files": files}, indent=2)
    write(folder / "receipt.json", receipt.encode(), 0o600)
    done = []
    try:
        for name, new in updates.items():
            path = target(home, name)
            if current(path) != before[name]:
                raise ValueError(f"changed while installing: {name}")
            write(path, *new)
            done.append(name)
            if current(path) != new:
                raise OSError(f"verification failed: {path}")
    except BaseException:
        for name in reversed(done):
            if current(dest[name]) == updates[name]:
                write(dest[name], *before[name])
        raise
    report.update(applied=True, backup=str(folder))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path(os.getenv("CODEX_HOME") or "~/.codex"))
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--replace", action="store_true", help="replace reviewed conflicting files")
    parser.add_argument("--expected", type=Path, help="optional baseline JSON, path -> {sha256} or null")
    parser.add_argument("--rollback", type=Path, help="backup directory from this installer")
    try:
        print(json.dumps(install(**vars(parser.parse_args())), indent=2))
    except (ValueError, KeyError, OSError, TypeError) as error:
        parser.exit(1, f"install failed: {error}\n")
