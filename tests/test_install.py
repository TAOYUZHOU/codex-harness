import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import install


class Installation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.cfg = self.home / "config.toml"
        self.cfg.write_text("untouched")
        self.entry = self.home / "AGENTS.md"
        self.entry.write_text("old")

    def test_plan_conflict(self):
        self.assertFalse(install.install(self.home)["applied"])
        with self.assertRaises(ValueError):
            install.install(self.home, apply=True)
        self.assertEqual(self.entry.read_text(), "old")
        self.assertFalse((self.home / "skills").exists())

    def test_round_trip(self):
        b = install.install(self.home, apply=True, replace=True)
        self.assertFalse(install.install(self.home, apply=True)["changed"])
        for name, data in install.payload().items():
            self.assertEqual((self.home / name).read_bytes(), data)
        install.install(self.home, apply=True, rollback=Path(b["backup"]))
        self.assertEqual(self.entry.read_text(), "old")
        self.assertEqual(self.cfg.read_text(), "untouched")
        self.assertFalse((self.home / install.FILES[0]).exists())

    def test_optional_protocol_upgrade(self):
        # Simulate a previous installation without the new on-demand file.
        name = "skills/proposition-driven-research/references/live.md"
        link = self.home / name
        core = "skills/yuzhou-collaboration/SKILL.md"
        research = "skills/proposition-driven-research/SKILL.md"
        for key, data in install.payload().items():
            if key != name:
                dest = self.home / key
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b"previous" if key in (core, research) else data)
        changed = {core, research, name}
        self.assertEqual(set(install.install(self.home)["changed"]), changed)
        self.assertFalse(link.exists())
        receipt = install.install(self.home, apply=True, replace=True)
        self.assertIn("references/live.md", (self.home / research).read_text())
        self.assertIn("proposition-driven-research/references/live.md",
                      (self.home / core).read_text())
        self.assertEqual(link.read_bytes(), (install.ROOT / name).read_bytes())
        install.install(self.home, apply=True, rollback=Path(receipt["backup"]))
        self.assertFalse(link.exists())
        self.assertEqual((self.home / core).read_bytes(), b"previous")
        self.assertEqual((self.home / research).read_bytes(), b"previous")

    def test_rollback_conflict(self):
        b = install.install(self.home, apply=True, replace=True)
        self.entry.write_text("later")
        with self.assertRaises(ValueError):
            install.install(self.home, apply=True, rollback=Path(b["backup"]))
        self.assertEqual(self.entry.read_text(), "later")
        self.assertTrue((self.home / install.FILES[0]).exists())

    def test_tampered_backup(self):
        b = Path(install.install(self.home, apply=True, replace=True)["backup"])
        (b / "AGENTS.md").write_text("different")
        with self.assertRaises(ValueError):
            install.install(self.home, apply=True, rollback=b)

    def test_no_symlink(self):
        (self.home / "skills").symlink_to(self.home)
        with self.assertRaises(ValueError):
            install.install(self.home, apply=True, replace=True)

    def test_restore_on_error(self):
        original = install.write

        def fail(path, data, mode):
            if path == self.home / install.FILES[2]:
                raise OSError("injected")
            original(path, data, mode)

        with patch.object(install, "write", fail), self.assertRaises(OSError):
            install.install(self.home, apply=True, replace=True)
        self.assertFalse((self.home / install.FILES[0]).exists())
        self.assertEqual(self.entry.read_text(), "old")

    def test_baseline_drift(self):
        p = self.home / "baseline.json"
        p.write_text(json.dumps(dict.fromkeys(install.FILES)))
        with self.assertRaisesRegex(ValueError, "baseline changed"):
            install.install(self.home, apply=True, replace=True, expected=p)
