"""Isolated synthetic fixtures. No network or account operations."""

import csv
import io
import json
import tempfile
import unittest
from copy import deepcopy
from datetime import timedelta
from pathlib import Path

from test_live import DIGEST, FIRST, GID, GP, MODEL, START, add_player, feed

from astra.pipeline import archive
from early.__main__ import publish, reports
from early.engine import summarize
from early.journal import results, update
from early.journal import verify as audit
from intel.__main__ import enrich
from live.__main__ import render
from live.engine import account, cycle
from live.store import append, content, encode, restore, verify

OPEN = START - timedelta(hours=60)
KEY = GID + "|total|"


def csv_bytes(rows):
    if not rows:
        return b""
    buff = io.StringIO()
    writer = csv.DictWriter(buff, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    return buff.getvalue().encode()


def fixture(root, t, d=None):
    if d is None:
        d = feed(t)
    files = {}
    for name in GP:
        files[name] = archive(root, name, csv_bytes(d["gp"][name]))
        d["sources"][name] = dict(sha256=files[name])
    manifest = "gp_nfl_manifest.json"
    d["sources"][manifest] = dict(
        sha256=archive(root, manifest, encode(dict(files=files)))
    )
    old = restore(root, DIGEST)
    s = deepcopy(old)
    rows, counts = cycle(s, d, MODEL, t)
    append(root, old, s, d, rows, counts)
    render(root, s, d, rows, counts)
    return s


def ready(t, line=14.5):
    d = feed(t, line)
    d["context"][GID] = dict(roof="dome")
    return d


class EarlyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_at(self, t, d=None, delay=0, load=None):
        fixture(self.root, t, d)

        def offline(_):
            raise AssertionError("no network")

        return update(
            self.root, clock=lambda: t + timedelta(seconds=delay), load=load or offline
        )

    def test_watch_then_lock_no_main_contamination(self):
        s, l = self.run_at(OPEN)
        self.assertEqual(account(s), (500, 0))
        self.assertFalse(l["primary"])
        self.assertEqual(s["notices"], [["WATCH", KEY]])
        w = s["watch"][KEY]
        t = OPEN + timedelta(minutes=4)
        s, l = self.run_at(t, ready(t, 15.5))
        self.assertEqual(account(s), (500, 10.1))
        self.assertEqual(account(l), (500, 0))
        self.assertFalse(l["primary"])
        self.assertEqual(s["first"][KEY]["line"], 14.5)
        self.assertEqual(s["latest"][KEY]["line"], 15.5)
        self.assertEqual(s["moves"], 1)
        self.assertEqual(s["watch"][KEY], w)
        primary = deepcopy(s["primary"])
        t += timedelta(minutes=30)
        s, l = self.run_at(t, ready(t, 17.5))
        self.assertEqual(s["primary"], primary)
        self.assertEqual([x[0] for x in s["notices"]], ["WATCH", "PAPER"])
        self.assertEqual(audit(self.root), 3)
        self.assertEqual(verify(self.root, DIGEST), 3)

    def test_missing_side_underround_or_delayed(self):
        d = ready(OPEN)
        d["gp"][GP[0]].pop()
        s, _ = self.run_at(OPEN, d)
        self.assertIsNone(s["first"][KEY]["no"])
        self.assertFalse(s["paired"])
        t = OPEN + timedelta(minutes=10)
        d = ready(t)
        d["gp"][GP[0]][1]["price"] = "3"
        s, _ = self.run_at(t, d)
        self.assertFalse(s["paired"])
        self.assertFalse(s["watch"])
        t += timedelta(minutes=10)
        s, _ = self.run_at(t, ready(t), delay=301)
        self.assertTrue(s["paired"])
        self.assertFalse(s["primary"])
        s, _ = self.run_at(t + timedelta(minutes=6), ready(t))
        self.assertFalse(s["primary"])

    def test_boundary_and_duplicate_source(self):
        s, _ = self.run_at(OPEN)
        t = OPEN + timedelta(minutes=1)
        s, _ = self.run_at(t, ready(OPEN))
        self.assertFalse(s["primary"])
        t = START - timedelta(hours=24, seconds=1)
        s, _ = self.run_at(t, ready(t), delay=1)
        self.assertFalse(s["primary"])
        t = START - timedelta(hours=24)
        s, l = self.run_at(t, ready(t))
        self.assertFalse(s["primary"])
        self.assertEqual(account(l), (500, 10.1))
        self.assertEqual(summarize(l, False)["bands"][-1]["positions"], 1)

    def test_history_only_and_resume(self):
        fixture(self.root, OPEN, ready(OPEN))
        t = OPEN + timedelta(hours=1)
        fixture(self.root, t, ready(t, 16.5))
        s, _ = update(self.root, True)
        self.assertIsNone(s["activated"])
        self.assertFalse(s["notices"])
        self.assertFalse(s["primary"])
        self.assertEqual(s["moves"], 1)
        old = s["head"]
        s, _ = update(self.root, clock=lambda: t)
        self.assertEqual(old, s["head"])
        t += timedelta(hours=1)
        s, _ = self.run_at(t, ready(t))
        self.assertEqual(s["primary"][KEY]["at"], t.isoformat())
        self.assertEqual(audit(self.root), 3)

    def test_missed_cycle_no_paper_replay(self):
        fixture(self.root, OPEN, ready(OPEN))
        s, _ = self.run_at(FIRST)
        self.assertIn(KEY, s["paired"])
        self.assertFalse(s["primary"])
        self.assertFalse(s["notices"])

    def test_late_clv_same_line_and_settlement(self):
        s, _ = self.run_at(OPEN, ready(OPEN))
        t = START - timedelta(minutes=29)
        s, l = self.run_at(t, feed(t, 15.5))
        self.assertFalse(s["closes"])
        t = START - timedelta(minutes=6)
        d = feed(t)
        d["gp"][GP[0]][0]["price"] = "3"
        s, l = self.run_at(t, d)
        self.assertAlmostEqual(s["closes"][KEY]["clv"], 3.5 / 3 - 1)
        self.assertFalse(l["closes"])
        t = START + timedelta(days=1)
        d = feed(t)
        d["games"][GID].update(
            home_score="25", away_score="7", game_type="REG", season="2026"
        )
        s, l = self.run_at(t, d, load=lambda _: csv_bytes([d["games"][GID]]))
        b = summarize(s, True)["bands"][1]
        self.assertEqual((b["n"], b["clv_n"], b["graded"]), (1, 1, 1))
        self.assertAlmostEqual(b["roi"], 2.49)
        self.assertIsNotNone(b["loss"])
        self.assertEqual(account(s), (524.9, 0))
        self.assertEqual(audit(self.root), 4)
        self.assertEqual(summarize(l, False)["bands"][0]["n"], 1)

    def test_unknown_player_then_out(self):
        d = ready(OPEN)
        pid = add_player(d)
        s, _ = self.run_at(OPEN, d)
        k = GID + "|receptions|" + pid
        self.assertIn("role", s["watch"][k]["risks"])
        self.assertIn("roster", s["watch"][k]["risks"])
        t = OPEN + timedelta(minutes=10)
        d = ready(t)
        add_player(d)
        d["context"][GID]["injuries"] = {pid: "Out"}
        s, _ = self.run_at(t, d)
        self.assertEqual(s["primary"][k]["reason"], "UNAVAILABLE")
        self.assertEqual(s["primary"][k]["action"], "PASS")

    def test_ambiguous_results_or_changed_schedule(self):
        s, _ = self.run_at(OPEN, ready(OPEN))
        t = START + timedelta(days=1)
        row = feed(t)["games"][GID]
        row.update(home_score="25", away_score="7", game_type="REG", season="2026")
        self.assertFalse(results(s, t, lambda _: csv_bytes([row, row]))["games"])
        row["gametime"] = "14:00"
        self.assertFalse(results(s, t, lambda _: csv_bytes([row]))["games"])
        d = feed(t)
        d["games"][GID] = row
        s, _ = self.run_at(t, d, load=lambda _: csv_bytes([row]))
        self.assertIn(GID, s["suspended"])
        self.assertFalse(s["settled"])

    def test_corrupt_raw_and_checkpoint(self):
        v = fixture(self.root, OPEN, ready(OPEN))
        e = content(self.root, "events", v["head"])
        path = self.root / "history" / GP[0] / (e["sources"][GP[0]]["sha256"] + ".gz")
        raw = path.read_bytes()
        path.write_bytes(b"corrupt")
        with self.assertRaises((ValueError, OSError)):
            update(self.root, clock=lambda: OPEN)
        path.write_bytes(raw)
        s, _ = update(self.root, clock=lambda: OPEN)
        s["primary"][KEY]["price"] = 100
        (self.root / "early-state.json").write_bytes(encode(s))
        with self.assertRaises(ValueError):
            update(self.root, clock=lambda: OPEN)

    def test_page_and_telemetry_are_sidecars(self):
        s, l = self.run_at(OPEN, ready(OPEN))
        fixed = [self.root / p for p in ("checkpoint.json", "live-status.json")]
        old = [f.read_bytes() for f in fixed]
        publish(self.root, s, l)
        enrich(self.root, clock=lambda: OPEN)
        self.assertEqual(old, [f.read_bytes() for f in fixed])
        doc = json.loads((self.root / "early-brief.json").read_bytes())
        self.assertEqual(doc["notices"][0]["proof"], l["head"])
        self.assertEqual(doc["balance"], [500, 10.1])
        page = (self.root / "site/index.html").read_text()
        self.assertNotIn(":START*/null", page)
        r, _ = reports(s, l, OPEN.isoformat())
        self.assertEqual(r["confirmed"]["total"]["decisions"], 0)
        self.assertEqual(r["early"]["total"]["positions"], 1)

    def test_delayed_first_sighting_is_never_actionable(self):
        later = OPEN + timedelta(seconds=301)
        s, _ = self.run_at(later, ready(OPEN))
        self.assertTrue(s["arrival"][KEY]["delayed"])
        self.assertNotIn(KEY, s["paired"])
        self.assertNotIn(KEY, s["first"])
        self.assertFalse(s["primary"])
        self.assertFalse(s["watch"])
        t = later + timedelta(minutes=1)
        s, _ = self.run_at(t, ready(t, 15.5))
        self.assertEqual(s["arrival"][KEY]["source"], OPEN.isoformat())
        self.assertEqual(s["first"][KEY]["source"], t.isoformat())
        self.assertEqual(s["primary"][KEY]["line"], 15.5)
