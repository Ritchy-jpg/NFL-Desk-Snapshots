import unittest
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from operations.settlement import early_loader, restrict, serialize
from test_finals import END, GAME, START

from early.journal import results
from live.engine import settle
from live.sources import URLS, stamp

G = GAME["game_id"]
DUE = stamp(START) + timedelta(hours=24)
R = dict(
    gid=G,
    start=START,
    pid="id",
    club="AA",
    market="carries",
    line=0.5,
    positive=True,
    price=2,
    action="PASS",
)
STAT = dict(
    game_id=G,
    team="AA",
    player_id="id",
    week="16",
    season="2026",
    season_type="REG",
    carries="1",
)


class Guard(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.book = dict(starts={G: START}, suspended=[], primary={"k": R}, settled={})
        self.data = dict(games={G: GAME}, stats=[STAT], alerts=[], sources={})
        self.record = dict(sha256="0" * 64, observed=DUE.isoformat(), games={G: END})

    def test_down(self):
        def down(url):
            raise OSError()

        restrict(self.root, self.book, self.data, DUE, down)
        settle(self.book, self.data, DUE)
        self.assertFalse(self.book["settled"])
        self.assertFalse(self.data["games"][G]["home_score"])

    def test_boundary_and_duplicate(self):
        restrict(
            self.root,
            self.book,
            self.data,
            DUE - timedelta(microseconds=1),
            lambda url: self.fail("too early"),
        )
        settle(self.book, self.data, DUE)
        self.assertFalse(self.book["settled"])

    def test_missing_participation_or_duplicate(self):
        for stats in ([STAT, STAT], [dict(STAT, player_id="other")]):
            data = dict(self.data, stats=stats)
            with patch("operations.settlement.proof", return_value=self.record):
                restrict(self.root, self.book, data, DUE)
            self.assertFalse(data["stats"])

    def test_both_ports_and_no_restatement(self):
        raw = {URLS["calendar"]: serialize([GAME]), URLS["stats"]: serialize([STAT])}
        with (
            patch("operations.settlement.proof", return_value=self.record),
            patch("operations.settlement.now", return_value=DUE),
        ):
            restrict(self.root, self.book, self.data, DUE)
            self.assertEqual(self.data["stats"], [STAT])
            other = results(
                self.book, DUE, early_loader(self.root, self.book, raw.__getitem__)
            )
            self.assertEqual(other["stats"], [STAT])
            settle(self.book, other, DUE)
            self.assertEqual(self.book["settled"]["k"]["y"], 1)
            self.data["stats"] = [dict(STAT, carries="0")]
            settle(self.book, self.data, DUE)
            self.assertEqual(self.book["settled"]["k"]["y"], 1)
            self.assertEqual(self.book["settled"]["k"]["profit"], 0)
