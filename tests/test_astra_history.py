"""Public archive integrity and age gates. No provider or remote repository."""

import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from astra.integrity import check
from astra.pipeline import archive, dump, fresh_book, pin_health

NOW = datetime(2026, 12, 1, tzinfo=UTC)
REPO = Path(__file__).resolve().parents[1]


def create(root, value):
    root.mkdir(exist_ok=True)
    (root / "runs").mkdir(exist_ok=True)
    digest = archive(root, "demo.csv", value.encode())
    dump(root / "ledger.json", {})
    meta = dict(asof=value, hashes={"demo.csv": digest}, paper={"ledger": {}})
    dump(root / "status.json", meta)
    dump(
        root / "runs" / (value + ".json"),
        dict(
            **meta,
            ledger_sha256=hashlib.sha256(
                (root / "ledger.json").read_bytes()
            ).hexdigest(),
        ),
    )
    (root / "index.html").write_text(value)


class HistoryTest(unittest.TestCase):
    def test_book_age_must_be_current_on_both_clocks(self):
        stamp = NOW.isoformat()
        q = dict(
            league="nfl",
            status="OK",
            reference_status="OK",
            kickoff_utc=(NOW + timedelta(days=1)).isoformat(),
            book_at_utc=stamp,
            observed_at_utc=stamp,
        )
        self.assertTrue(fresh_book(q, NOW))
        for key in ["observed_at_utc", "book_at_utc"]:
            self.assertFalse(
                fresh_book({**q, key: (NOW - timedelta(seconds=121)).isoformat()}, NOW)
            )
            self.assertFalse(
                fresh_book({**q, key: (NOW + timedelta(seconds=1)).isoformat()}, NOW)
            )

    def test_metadata_must_match_every_row(self):
        row = {"observed_at": (NOW - timedelta(minutes=45)).isoformat()}
        meta = dict(row, sport="nfl", active_selections=1)
        self.assertTrue(pin_health([row], meta, NOW)[1])
        self.assertFalse(pin_health([row], meta, NOW + timedelta(seconds=1))[1])
        self.assertFalse(pin_health([row, row], meta, NOW)[1])
        self.assertFalse(pin_health([dict(observed_at=NOW.isoformat())], meta, NOW)[1])

    def test_incomplete_ledger_or_history_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            create(root, "first")
            check(root, True)
            next(root.rglob("*.gz")).unlink()
            with self.assertRaises(ValueError):
                check(root, True)
            dump(root / "ledger.json", {"bad": 1})
            with self.assertRaises(ValueError):
                check(root)

    def test_restore_and_append_without_erasing_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            env = dict(os.environ, PYTHONPATH=str(REPO))
            for name in ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"):
                env.pop(name, None)

            def run(folder, *cmd):
                return subprocess.check_output(cmd, cwd=folder, env=env, text=True)

            run(base, "git", "init", "-q", "--bare", "data.git")
            remote = base / "data.git"
            run(remote, "git", "config", "uploadpack.allowFilter", "true")
            for n in ("one", "two"):
                run(base, "git", "init", "-q", n)
                work = base / n
                run(work, "git", "remote", "add", "origin", remote.as_uri())
                script = str(REPO / "astra/persist.sh")
                run(work, "bash", script, "restore")
                if n == "two":
                    self.assertEqual(
                        "one",
                        json.loads((work / ".astra/status.json").read_text())["asof"],
                    )
                create(work / ".astra", n)
                run(work, "bash", script, "publish")
            files = run(remote, "git", "ls-tree", "-r", "--name-only", "astra-data")
            self.assertEqual(files.count("runs/"), 2)
            self.assertEqual(files.count("history/"), 2)
